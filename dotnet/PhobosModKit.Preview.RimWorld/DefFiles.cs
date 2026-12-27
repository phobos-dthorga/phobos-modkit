using System.Collections;
using System.Reflection;
using System.Xml;
using Phobos.ModKit.Preview;
using RimWorld;
using UnityEngine;
using Verse;

namespace Phobos.ModKit.Preview.RimWorld;

/// <summary>
/// Reads Defs from a mod's own XML into the mod's own classes, enough for a screen to show them: parents, lists, classes named by
/// <c>Class</c>, references to other Defs and the usual short forms. Patches are not run, the game's own Defs are not read, and what this
/// cannot place is left out without a word: a picture shows what is missing.
/// </summary>
public static partial class DefFiles
{
    static readonly Dictionary<string, Type> types = new();
    static readonly Dictionary<string, XmlElement> parents = new();
    static readonly List<(object On, FieldInfo Field, string Name)> references = new();
    static readonly List<(IList List, Type Of, string Name)> listed = new();
    const BindingFlags Fields = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    /// <summary>The types a loaded assembly can give; one with a base the stand-ins lack is left out.</summary>
    static IEnumerable<Type> TypesOf(Assembly assembly)
    {
        try { return assembly.GetTypes(); }
        catch (ReflectionTypeLoadException e) { return e.Types.OfType<Type>(); }
    }

    public static Type? TypeOf(string name)
    {
        if (types.Count == 0)
        {
            foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies().Where(a => !(a.GetName().Name ?? "").StartsWith("System", StringComparison.Ordinal)))
            {
                foreach (Type type in TypesOf(assembly))
                {
                    types.TryAdd(type.FullName ?? type.Name, type);
                    types.TryAdd(type.Name, type);
                }
            }
        }
        return types.GetValueOrDefault(name);
    }

    /// <summary>Reads these files, and every XML file under these folders.</summary>
    public static void Read(params string[] paths)
    {
        var elements = new List<XmlElement>();
        foreach (string file in paths.SelectMany(p => Directory.Exists(p) ? Directory.GetFiles(p, "*.xml", SearchOption.AllDirectories).Order(StringComparer.Ordinal) : (IEnumerable<string>)new[] { p }))
        {
            var document = new XmlDocument();
            document.Load(file);
            elements.AddRange(document.DocumentElement!.ChildNodes.OfType<XmlElement>());
        }
        foreach (XmlElement element in elements)
        {
            if (element.GetAttribute("Name") is { Length: > 0 } name) parents[name] = element;
        }
        var made = new List<Def>();
        foreach (XmlElement element in elements)
        {
            if (element.GetAttribute("Abstract").Equals("true", StringComparison.OrdinalIgnoreCase)) continue;
            XmlElement whole = WithParents(element);
            string kind = whole.GetAttribute("Class") is { Length: > 0 } named ? named : whole.Name;
            if (TypeOf(kind) is not { } type || !typeof(Def).IsAssignableFrom(type)) continue;
            if (Make(type, whole) is not Def def) continue;
            typeof(DefDatabase<>).MakeGenericType(type).GetMethod("Add")!.Invoke(null, new object[] { def });
            made.Add(def);
        }
        foreach ((object on, FieldInfo field, string name) in references) field.SetValue(on, Named(field.FieldType, name));
        foreach ((IList list, Type of, string name) in listed)
        {
            if (Named(of, name) is { } def) list.Add(def);
        }
        references.Clear();
        listed.Clear();
        foreach (Def def in made) def.ResolveReferences();
        Bind();
    }

    static object? Named(Type of, string name) => typeof(DefDatabase<>).MakeGenericType(of).GetMethod("GetNamedSilentFail")!.Invoke(null, new object[] { name });

    /// <summary>Gives every [DefOf] class of the mods its Defs, as the game does once they are read.</summary>
    static void Bind()
    {
        foreach (Type type in types.Values.Distinct().Where(IsDefOf))
        {
            foreach (FieldInfo field in type.GetFields(BindingFlags.Static | BindingFlags.Public).Where(f => typeof(Def).IsAssignableFrom(KindOf(f))))
            {
                if (Named(field.FieldType, field.Name) is { } def) field.SetValue(null, def);
            }
        }
    }

    /// <summary>A field's type, or null where the stand-ins do not have it.</summary>
    static Type? KindOf(FieldInfo field)
    {
        try { return field.FieldType; }
        catch (Exception e) when (e is TypeLoadException or FileNotFoundException) { return null; }
    }

    static bool IsDefOf(Type type)
    {
        try { return type.IsDefined(typeof(DefOf), false); }
        catch (Exception e) when (e is FileNotFoundException or TypeLoadException) { return false; }   // marked with an attribute of a library not here, as a Harmony patch is
    }

    static XmlElement WithParents(XmlElement element)
    {
        if (element.GetAttribute("ParentName") is not { Length: > 0 } name || !parents.TryGetValue(name, out XmlElement? parent)) return element;
        var merged = (XmlElement)WithParents(parent).CloneNode(true);
        Merge(merged, element);
        if (element.HasAttribute("Class")) merged.SetAttribute("Class", element.GetAttribute("Class"));
        return merged;
    }

    /// <summary>Lays a child's elements over its parent's: a list grows, anything else is replaced, and Inherit="False" starts afresh.</summary>
    static void Merge(XmlElement into, XmlElement from)
    {
        foreach (XmlElement child in from.ChildNodes.OfType<XmlElement>())
        {
            var copy = (XmlElement)into.OwnerDocument.ImportNode(child, true);
            XmlElement? had = child.Name == "li" ? null : into.ChildNodes.OfType<XmlElement>().FirstOrDefault(e => e.Name == child.Name);
            if (had == null) into.AppendChild(copy);
            else if (child.GetAttribute("Inherit").Equals("false", StringComparison.OrdinalIgnoreCase) || !child.ChildNodes.OfType<XmlElement>().Any()) into.ReplaceChild(copy, had);
            else Merge(had, child);
        }
    }

    static object? Make(Type type, XmlElement from)
    {
        if (from.GetAttribute("Class") is { Length: > 0 } name)
        {
            if (TypeOf(name) is not { } given || !type.IsAssignableFrom(given)) return null;
            type = given;
        }
        if (type.IsAbstract) return null;
        object made;
        try { made = Activator.CreateInstance(type, true)!; }
        catch (Exception e) when (e is MissingMethodException or TargetInvocationException) { return null; }
        if (type.GetMethod("LoadDataFromXmlCustom", Fields) is { } own)
        {
            own.Invoke(made, new object[] { from });
            return made;
        }
        foreach (XmlElement child in from.ChildNodes.OfType<XmlElement>())
        {
            FieldInfo? field = null;
            for (Type? t = type; t != null && field == null; t = t.BaseType) field = t.GetField(child.Name, Fields | BindingFlags.DeclaredOnly);
            if (field == null || KindOf(field) == null) continue;
            if (typeof(Def).IsAssignableFrom(field.FieldType)) references.Add((made, field, child.InnerText.Trim()));
            else if (Value(field.FieldType, child) is { } value) field.SetValue(made, value);
        }
        return made;
    }

    static object? Value(Type type, XmlElement from)
    {
        if (ParseHelper.Read(type, from.InnerText) is { } read) return read;
        type = Nullable.GetUnderlyingType(type) ?? type;
        if (type.IsGenericType && type.GetGenericTypeDefinition() == typeof(List<>))
        {
            Type of = type.GetGenericArguments()[0];
            var list = (IList)Activator.CreateInstance(type)!;
            foreach (XmlElement item in from.ChildNodes.OfType<XmlElement>())
            {
                if (typeof(Def).IsAssignableFrom(of)) listed.Add((list, of, item.InnerText.Trim()));
                else if ((of == typeof(string) || of == typeof(Type) || of.IsValueType || of.IsGenericType ? Value(of, item) : Make(of, item)) is { } value) list.Add(value);
            }
            return list;
        }
        return type.IsValueType || type.IsInterface && from.GetAttribute("Class").Length == 0 || type.IsGenericType || type.IsArray ? null : Make(type, from);
    }
}
