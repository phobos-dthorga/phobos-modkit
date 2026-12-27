using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

namespace Phobos.ModKit.Assemblies;

/// <summary>
/// Why an opened file is not an assembly to read, or null when it is one. "no .NET metadata" is a true answer about a whole file, which
/// a caller may keep; the others say the file is damaged or still being written, and a caller asks again (1.344.1). Python's side of
/// this is `assemblies.unread`.
/// </summary>
static class Unreadable
{
    public static string? Why(PEReader pe)
    {
        // A file of zeros (its room taken, its content not written yet) passes for an object file with nothing in it.
        // One whose writing stopped inside its headers passes for a native DLL, but the sections it promises are blank.
        var sections = pe.PEHeaders.SectionHeaders;
        if (pe.PEHeaders.IsCoffOnly || sections.IsEmpty || sections.Any(s => s.VirtualSize == 0 && s.SizeOfRawData == 0))
        {
            return "not a whole program file (damaged, or not written yet)";
        }
        if (!pe.HasMetadata) return "no .NET metadata (a native DLL)";
        MetadataReader metadata = pe.GetMetadataReader();
        if (!metadata.IsAssembly || metadata.GetString(metadata.GetAssemblyDefinition().Name).Length == 0)
        {
            return "it names no assembly (damaged, or only partly written)";
        }
        return null;
    }
}
