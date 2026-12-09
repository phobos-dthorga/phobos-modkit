"""A RimWorld tile's outdoor temperature on any day of a world's past, worked out as the game works it out.

What the game does, summarised in our own words from the RimWorld 1.7 code (read 10 December 2026):

- A tile has one saved temperature, its yearly average, in tenths of a degree (the planet module reads the layer).
- **The season** moves it along a cosine through the 60-day year, coldest in the middle of the eleventh twelfth of the year in
  the north and warmest then in the south. How far it swings grows with distance from the equator: 3 degrees at the equator, 4 a
  tenth of the way to a pole, 28 at a pole, straight lines between.
- **Day-to-day weather** is added on top: smooth noise along time alone (three octaves, the first one cycle in 200,000 ticks,
  which is three and a third days), times 7 degrees. **Its seed is the tile's number only, never the world's seed**, so it is the
  same on every world, and any past day can be worked out again exactly. The noise is the well-known "gradient coherent noise" with
  a cubic ease; with only time moving it is one-dimensional, and uses only the first number of each of the 256 gradients.
- The gradients are a table inside the game's own assembly. **This module reads the table from the installed game and holds no
  copy of it**: it is found by its shape (256 groups of four 64-bit numbers, three making a vector of length one, the fourth 0).
- **A plant's growth by temperature**, for the game's ordinary crop: none at 0 degrees or below, rising to full at 6, full to 42,
  falling to none at 58.

What is not here, because a save does not hold the past: world-wide conditions that were running on a day (a volcanic winter cools
every tile; toxic fallout), and the sun's daily cycle, which the game adds for a map and which is left out on purpose (a daily
sample at one hour would only measure the hour).
"""
from __future__ import annotations

import math
from pathlib import Path
import struct

TICKS_PER_HOUR = 2500
TICKS_PER_DAY = 60000
DAYS_PER_QUADRUM = 15
TICKS_PER_QUADRUM = TICKS_PER_DAY * DAYS_PER_QUADRUM
DAYS_PER_YEAR = 60
QUADRUMS = ("Aprimay", "Jugust", "Septober", "Decembary")
TEMPERATURE_OFFSET = 300            # a saved tile temperature is (degrees + 300) * 10
COLDEST_YEAR_SHARE = 10 / 12        # where in the year the north is coldest: the start of the eleventh twelfth
SEASON_SWING = ((0.0, 3.0), (0.1, 4.0), (1.0, 28.0))    # distance from the equator (0 to 1) to degrees of swing
VARIATION_DEGREES = 7.0
VARIATION_FREQUENCY = 4.999999873689376e-06
VARIATION_OCTAVES = 3
VARIATION_SEED_SALT = 199372327
TILE_HASH = 397
GRADIENTS = 256
GROWTH = (0.0, 6.0, 42.0, 58.0)      # none at or below, full from, full to, none at or above
ASSEMBLY = "Assembly-CSharp.dll"
_MASK = 0xFFFFFFFF


class ClimateError(ValueError):
    pass


def find_assembly(game):
    """The game's own assembly in an install folder: beside the program in 1.7, under the Managed folder before it."""
    game = Path(game)
    for candidate in (game / ASSEMBLY, *sorted(game.glob("*_Data/Managed/" + ASSEMBLY))):
        if candidate.is_file():
            return candidate
    raise ClimateError(f"No {ASSEMBLY} in {game}: the day-to-day weather needs the installed game's own noise table.")


def gradient_xs(assembly):
    """The first number of each of the game's 256 noise gradients, read from its assembly. The table is found by its shape, so
    nothing of it is kept here."""
    data = Path(assembly).read_bytes()
    zero = b"\x00" * 8
    size = GRADIENTS * 32
    at = 0
    while True:
        at = data.find(zero, at)
        if at < 0:
            raise ClimateError(f"{Path(assembly).name} holds no noise gradient table that this tool knows the shape of.")
        start = at - 24
        if start >= 0 and start + size <= len(data) and _is_table(data, start):
            return [struct.unpack_from("<d", data, start + 32 * k)[0] for k in range(GRADIENTS)]
        at += 1


def _is_table(data, start):
    for k in range(GRADIENTS):
        x, y, z, w = struct.unpack_from("<4d", data, start + 32 * k)
        if w != 0.0 or not abs(x * x + y * y + z * z - 1.0) < 1e-4:
            return False
    return True


def _int32(value):
    value &= _MASK
    return value - (1 << 32) if value & 0x80000000 else value


def variation_seed(tile):
    """The seed of a surface tile's day-to-day weather: the tile's number and one fixed number, mixed as the game mixes them."""
    seed = _int32(tile * TILE_HASH)
    return _int32(seed ^ (VARIATION_SEED_SALT + 2654435769 + _int32(seed << 6) + (seed >> 2)))


def swing(distance):
    """Degrees the season swings a tile's temperature, by its distance from the equator (0 at it, 1 at a pole)."""
    if distance <= SEASON_SWING[0][0]:
        return SEASON_SWING[0][1]
    for (x0, y0), (x1, y1) in zip(SEASON_SWING, SEASON_SWING[1:]):
        if distance <= x1:
            return y0 + (y1 - y0) * (distance - x0) / (x1 - x0)
    return SEASON_SWING[-1][1]


def plant_growth(celsius, bounds=GROWTH):
    """How fast the game's ordinary crop grows at a temperature, 0 to 1."""
    least, full_from, full_to, most = bounds
    if celsius <= least or celsius >= most:
        return 0.0
    if celsius < full_from:
        return (celsius - least) / (full_from - least)
    if celsius > full_to:
        return (most - celsius) / (most - full_to)
    return 1.0


def quadrum_of(abs_tick):
    return abs_tick // TICKS_PER_QUADRUM


def quadrum_label(index, first_year=5500):
    """A quadrum's name and year, counted from the world's first year (5500 unless the scenario says otherwise)."""
    return f"{QUADRUMS[index % 4]} {first_year + index // 4}"


class Climate:
    """Temperatures of a world's surface tiles. temperatures: the saved layer (tenths of a degree, offset by 300); heights: each
    tile's height above the equator's plane on the unit sphere (the planet shape's ys); gradients: gradient_xs() of the game."""

    def __init__(self, temperatures, heights, gradients):
        if len(gradients) != GRADIENTS:
            raise ClimateError(f"A noise table has {GRADIENTS} gradients, not {len(gradients)}.")
        self.temperatures = temperatures
        self.heights = heights
        self.gradients = gradients
        self._tiles = {}

    def average(self, tile):
        return self.temperatures[tile] / 10 - TEMPERATURE_OFFSET

    def _tile(self, tile):
        known = self._tiles.get(tile)
        if known is None:
            height = self.heights[tile]
            known = self._tiles[tile] = (self.average(tile), swing(abs(height)) * (1 if height >= 0 else -1), variation_seed(tile))
        return known

    def seasonal(self, tile, abs_tick):
        """The temperature the season alone gives a tile at a tick counted from the world's first year."""
        average, amplitude, _ = self._tile(tile)
        year = (max(1, abs_tick) / TICKS_PER_DAY) % DAYS_PER_YEAR / DAYS_PER_YEAR
        return average - amplitude * math.cos(2 * math.pi * (year - COLDEST_YEAR_SHARE))

    def variation(self, tile, abs_tick):
        """The day-to-day weather's degrees on top of the season, at a tick."""
        x = abs_tick * VARIATION_FREQUENCY
        seed = self._tile(tile)[2]
        gradients = self.gradients
        total, weight = 0.0, 1.0
        for octave in range(VARIATION_OCTAVES):
            salt = 1013 * ((seed + octave) & _MASK)
            low = int(x) if x > 0 else int(x) - 1
            ease = x - low
            ease = ease * ease * (3.0 - 2.0 * ease)
            n = (1619 * low + salt) & _MASK
            a = gradients[(n ^ (n >> 8)) & 0xFF] * (x - low)
            n = (1619 * (low + 1) + salt) & _MASK
            b = gradients[(n ^ (n >> 8)) & 0xFF] * (x - low - 1)
            total += (a + (b - a) * ease) * 2.12 * weight
            x *= 2.0
            weight *= 0.5
        return total * VARIATION_DEGREES

    def real(self, tile, abs_tick):
        return self.seasonal(tile, abs_tick) + self.variation(tile, abs_tick)


def sample_ticks(ticks_game, game_start, hour):
    """The tick of every daily sample in a game so far, counted from the world's first year: one each day of play, at the same
    hour of the game's own tick count (hour 0 is the tick the game began at, and every 24 hours after)."""
    hours = ticks_game // TICKS_PER_HOUR
    return [h * TICKS_PER_HOUR + game_start for h in range(hour % 24, hours + 1, 24)]


def daily(climate, tile, ticks):
    """A tile's daily samples by quadrum: {quadrum: [[the season's degrees, the real degrees], ...]}, a day each, rounded to a tenth.
    A repository's own rule can then work out from them whatever it measures by the day, such as a frost's harm."""
    record = {}
    for tick in ticks:
        season = climate.seasonal(tile, tick)
        record.setdefault(tick // TICKS_PER_QUADRUM, []).append([round(season, 1), round(season + climate.variation(tile, tick), 1)])
    return record


def growing(climate, tile, ticks):
    """A tile's growing record by quadrum from its daily samples: {quadrum: [days, growth in the temperatures it really had,
    growth by the season alone]}, each growth the sum over the days of plant_growth."""
    record = {}
    for tick in ticks:
        season = climate.seasonal(tile, tick)
        entry = record.setdefault(tick // TICKS_PER_QUADRUM, [0, 0.0, 0.0])
        entry[0] += 1
        entry[1] += plant_growth(season + climate.variation(tile, tick))
        entry[2] += plant_growth(season)
    return record
