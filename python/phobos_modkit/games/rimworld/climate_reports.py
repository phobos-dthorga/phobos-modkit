"""The climate report: how well the game's ordinary crop would have grown at each place on the world map, quadrum by quadrum,
in the temperatures its tile really had against the season's alone. The climate module says how the temperatures are worked out."""
from __future__ import annotations

from ...query import Filters
from ...report import Chart, ChartSeries, Report, Table
from . import climate
from . import planet
from . import save as saves

SURFACE = "0"
POOR, GOOD = 0.85, 1.15            # a quadrum's growth against the season's, below and above which it is called poor or good
LIMITS = ("Past world-wide conditions (a volcanic winter, toxic fallout) are not in a save, so they are not in these figures. "
          "The sun's daily cycle is left out: each day is one sample, at the same hour of play.")


def places(conn, def_="Settlement", faction=None):
    """World objects on the surface with a tile: (object ID, name, faction reference, faction name, faction def, tile)."""
    filters = Filters()
    filters.text("def", def_, "class")
    filters.text("faction_name", faction, "faction_def")
    found = []
    for object_id, name, ref, faction_name, faction_def, tile in conn.execute(
            "SELECT object_id, name, faction, faction_name, faction_def, tile FROM world_object_view" + filters.where
            + " ORDER BY object_id", filters.params):
        number, _, layer = str(tile or "").partition(",")
        if number.isdigit() and (layer or SURFACE) == SURFACE:
            found.append((object_id, name or "", ref or "", faction_name or "", faction_def or "", int(number)))
    return found


def ratio(real, season):
    """A quadrum's growth against the season's: 1 where the season grows almost nothing, since there is no harvest to fail."""
    return 1.0 if season < 0.5 else real / season


def gather(conn, cache, game, def_="Settlement", faction=None, hour="12", gradients=None, days=0, every_day=False):
    """The growing record of every matching place: (quadrums, places, game facts). quadrums: [{index, label}]; each place: {id,
    name, faction, factionName, factionDef, tile, average, swing, days, real, season}, the last three one figure a quadrum; with
    days, each also has lastDays: its newest daily samples as [tick, the season's degrees, the real degrees, growth by the
    season, real growth]; with every_day, each also has daily: for every quadrum, its days' [season's degrees, real degrees]."""
    row = conn.execute("SELECT ticks_game, game_start_abs_tick, starting_year FROM game").fetchone()
    temperatures = planet.layer_from_index(conn, "tileTemperature", "H")
    if row is None or row[0] is None or temperatures is None:
        raise saves.SaveError("This save holds no game clock or no temperature layer for its planet's surface.")
    ticks_game, game_start, first_year = int(row[0]), int(row[1] or 0), int(row[2] or 5500)
    subdivisions = planet.subdivisions_for(len(temperatures))
    if subdivisions is None:
        raise saves.SaveError(f"This world has {len(temperatures):,} surface tiles, which is not a whole planet: its tiles' "
                              "places cannot be rebuilt, so the seasons cannot be worked out.")
    shape = planet.load_shape(cache, subdivisions)
    try:
        model = climate.Climate(temperatures, shape.ys, gradients or climate.gradient_xs(climate.find_assembly(game)))
    except climate.ClimateError as problem:
        raise saves.SaveError(str(problem)) from None
    first, last = climate.quadrum_of(game_start), climate.quadrum_of(game_start + ticks_game)
    quadrums = [{"index": q, "label": climate.quadrum_label(q, first_year)} for q in range(first, last + 1)]
    by_hour = {}
    found = []
    for object_id, name, ref, faction_name, faction_def, tile in places(conn, def_, faction):
        at = object_id % 24 if hour == "own" else int(hour) % 24
        if at not in by_hour:
            by_hour[at] = climate.sample_ticks(ticks_game, game_start, at)
        record = climate.growing(model, tile, by_hour[at])
        cells = [record.get(q["index"], (0, 0.0, 0.0)) for q in quadrums]
        found.append({"id": object_id, "name": name, "faction": ref, "factionName": faction_name, "factionDef": faction_def,
                      "tile": tile, "average": round(model.average(tile), 1), "swing": round(abs(model._tile(tile)[1]), 1),
                      "days": [c[0] for c in cells], "real": [round(c[1], 4) for c in cells],
                      "season": [round(c[2], 4) for c in cells]})
        if every_day:
            by_day = climate.daily(model, tile, by_hour[at])
            found[-1]["daily"] = [by_day.get(q["index"], []) for q in quadrums]
        if days > 0:
            found[-1]["lastDays"] = [
                [tick, round(season, 3), round(real, 3), round(climate.plant_growth(season), 4), round(climate.plant_growth(real), 4)]
                for tick in by_hour[at][-days:]
                for season, real in [(model.seasonal(tile, tick), model.real(tile, tick))]]
    facts = {"ticksGame": ticks_game, "gameStartAbsTick": game_start, "firstYear": first_year, "hour": hour}
    return quadrums, found, facts


def report_climate(conn, cache, game, def_="Settlement", faction=None, hour="12", top=30, gradients=None, days=0, every_day=False):
    """How crops would have grown at each place, quadrum by quadrum, since the game began."""
    quadrums, found, facts = gather(conn, cache, game, def_, faction, hour, gradients, days, every_day)
    report = Report("Climate: how crops would have grown at each place, quadrum by quadrum")
    report.extra_data = {"quadrums": quadrums, "places": found, "game": facts}
    if not found:
        report.lines.append("No place on the surface matches.")
        return report
    moved = 0
    rows = []
    poor_by, good_by, mean_by = [0] * len(quadrums), [0] * len(quadrums), []
    for place in found:
        ratios = [ratio(real, season) for days, real, season in zip(place["days"], place["real"], place["season"]) if days]
        if any(abs(r - 1.0) > 0.005 for r in ratios):
            moved += 1
        for i, (days, real, season) in enumerate(zip(place["days"], place["real"], place["season"])):
            if days:
                poor_by[i] += ratio(real, season) < POOR
                good_by[i] += ratio(real, season) > GOOD
        if ratios:
            rows.append([place["name"], place["factionName"], f"{place['average']:.1f}", f"{place['swing']:.1f}",
                         f"{min(ratios):.2f}", f"{max(ratios):.2f}", sum(r < POOR for r in ratios), sum(r > GOOD for r in ratios)])
    for i in range(len(quadrums)):
        ratios = [ratio(p["real"][i], p["season"][i]) for p in found if p["days"][i]]
        mean_by.append(sum(ratios) / len(ratios) if ratios else None)
    report.lines.append(
        f"{len(found):,} places over {len(quadrums):,} quadrums. **At {len(found) - moved:,} of them the weather never changed how "
        f"crops grow**: their tiles stay inside the temperatures where the game's ordinary crop grows at full speed (6 to 42 "
        f"degrees), or where it does not grow at all, whatever the day-to-day weather. At the other {moved:,} it did.")
    report.lines.append(f"A quadrum's growth is called poor below {POOR:.2f} of the season's and good above {GOOD:.2f}. " + LIMITS)
    rows.sort(key=lambda r: (-(r[6] + r[7]), r[0]))
    report.section("Places the weather moved most", Table(
        ["Place", "Faction", "Yearly average", "Season's swing", "Poorest quadrum", "Best quadrum", "Poor quadrums", "Good quadrums"],
        rows[:top]))
    shown = list(range(len(quadrums)))[-top:]
    report.section("By quadrum", Table(
        ["Quadrum", "Places with a poor quadrum", "Places with a good one", "Growth against the season's, on average"],
        [[quadrums[i]["label"], poor_by[i], good_by[i], "-" if mean_by[i] is None else f"{mean_by[i]:.3f}"] for i in shown]),
        Chart("Poor and good quadrums", "How many places had a poor or a good quadrum for crops, quadrum by quadrum.",
              [quadrums[i]["label"] for i in shown],
              [ChartSeries("Poor", [poor_by[i] for i in shown], "risk"), ChartSeries("Good", [good_by[i] for i in shown], "success")],
              kind="line", value_label="Quadrum"))
    return report
