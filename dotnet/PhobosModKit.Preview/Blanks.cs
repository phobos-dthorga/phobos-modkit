using System.Reflection;
using System.Reflection.Metadata;
using System.Text;

namespace Phobos.ModKit.Preview;

/// <summary>
/// Writes a blank for everything a mod names in the game's assemblies that the stand-ins do not have, so the mod's own file runs: a method
/// that gives nothing back and says it was asked, a field with nothing in it, a type with only what the mod names and the interfaces its
/// shape declares. Shapes come from the reference assemblies the mod is built against, which hold no code; the mod and the stand-ins are
/// read, never run, here.
/// </summary>
public static class Blanks
{
    /// <param name="args">The folder to write into, then the mods' assemblies, the reference assemblies the stand-ins, and the names
    /// of libraries that have no stand-in and are blank from end to end, each a list joined with '|'.</param>
    public static int Run(string[] args)
    {
        List<Read> Open(int i) => args[i].Split('|', StringSplitOptions.RemoveEmptyEntries).Select(p => new Read(p)).ToList();
        List<Read> mods = Open(1), references = Open(2), standIns = Open(3);
        string[] libraries = args[4].Split('|', StringSplitOptions.RemoveEmptyEntries);
        var work = new Work(mods, references, standIns, libraries);
        Directory.CreateDirectory(args[0]);
        foreach (string name in standIns.Select(s => s.Name).Concat(libraries))
        {
            string file = Path.Combine(args[0], name + ".cs"), text = work.Source(name);
            // Left alone when nothing changed, so a build that is up to date stays so.
            if (!File.Exists(file) || File.ReadAllText(file) != text) File.WriteAllText(file, text);
        }
        foreach (string left in work.Left.Order(StringComparer.Ordinal)) Console.WriteLine(left);
        return 0;
    }

    sealed class Work
    {
        readonly Dictionary<string, Read.Type> real = new(), have = new();
        readonly HashSet<string> assemblies;
        readonly IReadOnlyCollection<string> libraries;
        /// <summary>What to write: each type's members by name and signature, or a type alone.</summary>
        readonly SortedDictionary<string, SortedSet<string>> wanted = new(StringComparer.Ordinal);
        /// <summary>The interfaces each written type carries, for code that uses it as one: a compiled foreach asks its enumerator to be IDisposable.</summary>
        readonly Dictionary<string, List<Carried>> carries = new();
        /// <summary>.NET's own types, whose interfaces the game's types carry.</summary>
        readonly Lazy<Read> net = new(() => new Read(typeof(object).Assembly.Location));
        /// <summary>What stays missing, and why.</summary>
        internal List<string> Left { get; private set; } = new();

        internal Work(List<Read> mods, List<Read> references, List<Read> standIns, IReadOnlyCollection<string> libraries)
        {
            this.libraries = libraries;
            assemblies = standIns.Select(s => s.Name).Concat(libraries).ToHashSet();
            foreach (Read.Type type in references.SelectMany(r => r.Types.Values)) real[type.Name] = type;
            foreach (Read.Type type in standIns.SelectMany(s => s.Types.Values)) have[type.Name] = type;
            foreach (Read mod in mods) Ask(mod.Reader);
            Left = Left.Distinct().ToList();
        }

        void Ask(MetadataReader mod)
        {
            foreach (TypeReferenceHandle handle in mod.TypeReferences)
            {
                if (IsOurs(mod, handle)) Want(PlainNames.Of(mod, handle));
            }
            foreach (MemberReferenceHandle handle in mod.MemberReferences)
            {
                MemberReference member = mod.GetMemberReference(handle);
                if (member.Parent.Kind is not (HandleKind.TypeReference or HandleKind.TypeSpecification) || PlainNames.Of(mod, member.Parent) is not { } type || !real.ContainsKey(type) && !have.ContainsKey(type)) continue;
                string name = mod.GetString(member.Name);
                WantMember(type, name + (member.GetKind() == MemberReferenceKind.Method ? PlainNames.Written(member.DecodeMethodSignature(PlainNames.One, null)) : " : " + member.DecodeFieldSignature(PlainNames.One, null)));
            }
        }

        bool IsOurs(MetadataReader mod, TypeReferenceHandle handle)
        {
            EntityHandle scope = mod.GetTypeReference(handle).ResolutionScope;
            return scope.Kind == HandleKind.TypeReference ? IsOurs(mod, (TypeReferenceHandle)scope)
                : scope.Kind == HandleKind.AssemblyReference && assemblies.Contains(mod.GetString(mod.GetAssemblyReference((AssemblyReferenceHandle)scope).Name));
        }

        void Want(string type)
        {
            if (have.ContainsKey(type) || wanted.ContainsKey(type)) return;
            if (!real.TryGetValue(type, out Read.Type? shape))
            {
                Left.Add(type + ": not in the reference assemblies");
                return;
            }
            wanted[type] = new SortedSet<string>(StringComparer.Ordinal);
            int nested = type.LastIndexOf('/');
            if (nested > 0) Want(type[..nested]);
            if (shape.Base != null && real.ContainsKey(shape.Base)) Want(shape.Base);
            try
            {
                foreach (GenericParameterHandle p in shape.From.Reader.GetTypeDefinition(shape.Handle).GetGenericParameters()) Meet(Limits(shape.From.Reader, p), shape);
            }
            catch (CSharpNames.Unsaid) { }   // said when the type is written
            if (Kind(shape) is "enum" or "delegate") return;
            foreach (InterfaceImplementationHandle i in shape.From.Reader.GetTypeDefinition(shape.Handle).GetInterfaceImplementations()) Carry(shape, shape.From.Reader.GetInterfaceImplementation(i).Interface);
        }

        /// <summary>An interface a written type carries: its name, what C# calls it, what it is made with, and its shape where it leaves members to be answered.</summary>
        sealed record Carried(string Name, string Written, string[] With, Read.Type? Open);

        /// <summary>Gives a written type one of the interfaces its shape declares, whole or not at all.</summary>
        void Carry(Read.Type shape, EntityHandle handle)
        {
            string name = PlainNames.Of(shape.From.Reader, handle)!;
            Read.Type? open = have.GetValueOrDefault(name);
            // One that is written here too answers for itself, so it leaves nothing open.
            if (open == null && !real.ContainsKey(name) && !net.Value.Types.TryGetValue(name, out open))
            {
                Left.Add(shape.Name + ": without " + name + ", which is not in the reference assemblies");
                return;
            }
            CSharpNames.One.Met.Clear();
            try
            {
                string written = BaseWritten(shape.From.Reader, handle);
                var carried = new Carried(name, written, handle.Kind == HandleKind.TypeSpecification ? CSharpNames.One.With : [], open);
                if (Kind(shape) != "interface") Answers(shape, carried);
                Meet(written, shape);
                if (open != null && Kind(shape) != "interface") Match(shape, carried);
                if (!carries.TryGetValue(shape.Name, out List<Carried>? all)) carries[shape.Name] = all = new List<Carried>();
                all.Add(carried);
            }
            catch (CSharpNames.Unsaid)
            {
                CSharpNames.One.Met.Clear();
                Left.Add(shape.Name + ": without " + name + ", which cannot be written in C#");
            }
        }

        static IEnumerable<MethodDefinition> Asked(Carried it) => it.Open == null ? [] : it.Open.From.Reader.GetTypeDefinition(it.Open.Handle).GetMethods()
            .Select(it.Open.From.Reader.GetMethodDefinition).Where(m => (m.Attributes & MethodAttributes.Abstract) != 0);

        /// <summary>
        /// Asks for the type's own public members that answer an interface's, so they are written and what a mod overrides is what is
        /// reached. By what a thing equals is left out: a blank would say no to itself.
        /// </summary>
        void Match(Read.Type of, Carried it)
        {
            if (it.Name == "System.IEquatable`1") return;
            foreach (MethodDefinition asked in Asked(it))
            {
                if (Own(of, it, asked) is ({ } at, { } member) && !have.ContainsKey(at.Name)) WantMember(at.Name, member);
            }
        }

        /// <summary>The type's own public member, or one it descends to, with an interface member's name and shape.</summary>
        (Read.Type At, string Member)? Own(Read.Type of, Carried it, MethodDefinition asked)
        {
            string name = it.Open!.From.Reader.GetString(asked.Name);
            string shape = Spelled(asked.DecodeSignature(CSharpNames.One, it.With));
            // A blank is given every "out" as "ref", which answers no interface.
            if (shape.Contains("(ref ", StringComparison.Ordinal) || shape.Contains(", ref ", StringComparison.Ordinal)) return null;
            for (string? at = of.Name; at != null; at = (have.GetValueOrDefault(at) ?? real.GetValueOrDefault(at))?.Base)
            {
                foreach (Read.Type? type in new[] { have.GetValueOrDefault(at), real.GetValueOrDefault(at) })
                {
                    if (type == null) continue;
                    MetadataReader r = type.From.Reader;
                    foreach ((string member, EntityHandle handle) in type.Members)
                    {
                        if (handle.Kind != HandleKind.MethodDefinition || !member.StartsWith(name + "(", StringComparison.Ordinal)) continue;
                        MethodDefinition method = r.GetMethodDefinition((MethodDefinitionHandle)handle);
                        if ((method.Attributes & MethodAttributes.MemberAccessMask) != MethodAttributes.Public || (method.Attributes & MethodAttributes.Static) != 0) continue;
                        // Only looked at: the types it is written with are not asked for.
                        List<string> met = CSharpNames.One.Met.ToList();
                        try
                        {
                            if (Spelled(method.DecodeSignature(CSharpNames.One, null)) == shape) return (type, member);
                        }
                        catch (CSharpNames.Unsaid) { }   // then it is not the one asked for
                        CSharpNames.One.Met.IntersectWith(met);
                    }
                }
            }
            return null;
        }

        static string Spelled(MethodSignature<string> s) => "`" + s.GenericParameterCount + "(" + string.Join(", ", s.ParameterTypes) + ") : " + s.ReturnType;

        /// <summary>What a type must say for itself to carry an interface: a blank for each member it has no public one for.</summary>
        List<string> Answers(Read.Type of, Carried it)
        {
            var answers = new List<string>();
            if (it.Open == null) return answers;
            MetadataReader r = it.Open.From.Reader;
            TypeDefinition d = r.GetTypeDefinition(it.Open.Handle);
            if (Asked(it).Any(m => (m.Attributes & MethodAttributes.Static) != 0)) throw new CSharpNames.Unsaid();
            string Say(string name) => "global::Phobos.ModKit.Preview.Surface.Blank(\"" + of.Name + "." + name + "\");";
            // By hand: the stand-ins', which C# finds by itself. Written: a blank of ours.
            (bool ByHand, bool Written) Has(MethodDefinition asked) => Own(of, it, asked) is not ({ } at, { } member) ? default
                : have.GetValueOrDefault(at.Name) == at ? (true, false) : (false, wanted.TryGetValue(at.Name, out SortedSet<string>? members) && members.Contains(member));
            var inside = new HashSet<string>();
            foreach (PropertyDefinition p in d.GetProperties().Select(r.GetPropertyDefinition))
            {
                PropertyAccessors ways = p.GetAccessors();
                List<MethodDefinition> open = new[] { ways.Getter, ways.Setter }.Where(h => !h.IsNil).Select(r.GetMethodDefinition).Where(m => (m.Attributes & MethodAttributes.Abstract) != 0).ToList();
                foreach (MethodDefinition way in open) inside.Add(r.GetString(way.Name));
                if (open.Count == 0 || open.All(w => Has(w).ByHand)) continue;
                MethodSignature<string> s = p.DecodeSignature(CSharpNames.One, it.With);
                string given = string.Join(", ", s.ParameterTypes.Select((t, i) => t + " a" + i)), passed = string.Join(", ", s.ParameterTypes.Select((_, i) => "a" + i));
                string name = r.GetString(p.Name), body = "";
                foreach (MethodDefinition way in open)
                {
                    string own = r.GetString(way.Name);
                    bool gives = own.StartsWith("get_", StringComparison.Ordinal);
                    string call = "this.@" + own + "(" + passed + (gives ? "" : (passed.Length == 0 ? "" : ", ") + "value") + ");";
                    body += (gives ? " get { " : " set { ") + (Has(way).Written ? (gives ? "return " : "") + call : Say(own) + (gives ? " return " + Nothing(s.ReturnType) + ";" : "")) + " }";
                }
                answers.Add(s.ReturnType + " " + it.Written + "." + (given.Length == 0 ? "@" + name : "this[" + given + "]") + " {" + body + " }");
            }
            foreach (EventDefinition e in d.GetEvents().Select(r.GetEventDefinition))
            {
                EventAccessors ways = e.GetAccessors();
                List<MethodDefinition> open = new[] { ways.Adder, ways.Remover }.Select(r.GetMethodDefinition).Where(m => (m.Attributes & MethodAttributes.Abstract) != 0).ToList();
                foreach (MethodDefinition way in open) inside.Add(r.GetString(way.Name));
                if (open.Count > 0 && !open.All(w => Has(w).ByHand)) answers.Add("event " + BaseWritten(r, e.Type, it.With) + " " + it.Written + ".@" + r.GetString(e.Name) + " { add { } remove { } }");
            }
            foreach (MethodDefinition method in Asked(it))
            {
                string name = r.GetString(method.Name);
                if (inside.Contains(name)) continue;
                MethodSignature<string> s = method.DecodeSignature(CSharpNames.One, it.With);
                if (s.ReturnType.StartsWith("ref ", StringComparison.Ordinal)) throw new CSharpNames.Unsaid();
                bool equals = it.Name == "System.IEquatable`1";
                if (!equals && Has(method) is { ByHand: true } or { Written: true }) continue;
                HashSet<int> outs = method.GetParameters().Select(r.GetParameter).Where(p => (p.Attributes & ParameterAttributes.Out) != 0).Select(p => p.SequenceNumber - 1).ToHashSet();
                bool Out(int i) => outs.Contains(i) && s.ParameterTypes[i].StartsWith("ref ", StringComparison.Ordinal);
                string given = string.Join(", ", s.ParameterTypes.Select((t, i) => (Out(i) ? "out " + t[4..] : t) + " a" + i));
                string generic = s.GenericParameterCount == 0 ? "" : "<" + string.Join(", ", Enumerable.Range(0, s.GenericParameterCount).Select(i => "M" + i)) + ">";
                // Two of a blank type are told apart by what .NET itself goes by, or one would not be found in a list it is in.
                string body = equals ? "return ((object)this).Equals(a0);"
                    : Say(name) + string.Concat(Enumerable.Range(0, s.ParameterTypes.Length).Where(Out).Select(i => " a" + i + " = default!;")) + (s.ReturnType == "void" ? "" : " return " + Nothing(s.ReturnType) + ";");
                answers.Add(s.ReturnType + " " + it.Written + ".@" + name + generic + "(" + given + ") { " + body + " }");
            }
            return answers;
        }

        /// <summary>What a blank gives back: nothing, or a walk that ends at once where a foreach would ask it to begin.</summary>
        static string Nothing(string type)
        {
            const string walk = "global::System.Collections.Generic.IEnumerator<";
            return type.StartsWith(walk, StringComparison.Ordinal) ? "global::System.Linq.Enumerable.Empty<" + type[walk.Length..^1] + ">().GetEnumerator()"
                : type == "global::System.Collections.IEnumerator" ? "global::System.Array.Empty<object>().GetEnumerator()" : "default!";
        }

        void WantMember(string type, string member)
        {
            // A member is found on the type named or on any it descends from.
            for (string? at = type; at != null; at = (have.GetValueOrDefault(at) ?? real.GetValueOrDefault(at))?.Base)
            {
                if (have.TryGetValue(at, out Read.Type? had) && had.Members.ContainsKey(member)) return;
            }
            if (!real.TryGetValue(type, out Read.Type? shape) || !shape.Members.TryGetValue(member, out EntityHandle handle))
            {
                Left.Add(type + "." + member + ": not in the reference assemblies");
                return;
            }
            if (have.TryGetValue(type, out Read.Type? standIn) && Clash(standIn, member) is { } with)
            {
                Left.Add(type + "." + member + ": the stand-in has " + with);
                return;
            }
            try
            {
                Meet(handle.Kind == HandleKind.FieldDefinition ? Field(shape, (FieldDefinitionHandle)handle) : Method(shape, (MethodDefinitionHandle)handle, false), shape);
            }
            catch (CSharpNames.Unsaid)
            {
                Left.Add(type + "." + member + ": cannot be written in C#");
                return;
            }
            Want(type);
            if (!wanted.TryGetValue(type, out SortedSet<string>? members)) wanted[type] = members = new SortedSet<string>(StringComparer.Ordinal);
            members.Add(member);
        }

        /// <summary>A stand-in's member that C# would not let the blank stand beside: a hand-written one of another shape, to be put right by hand.</summary>
        static string? Clash(Read.Type standIn, string member)
        {
            int open = member.IndexOf('('), space = member.IndexOf(" : ", StringComparison.Ordinal);
            bool method = open >= 0;
            string name = member[..(method ? open : space)];
            string bare = name.StartsWith("get_", StringComparison.Ordinal) || name.StartsWith("set_", StringComparison.Ordinal) ? name[4..] : name;
            foreach (string had in standIn.Members.Keys)
            {
                int hadOpen = had.IndexOf('(');
                string hadName = had[..(hadOpen >= 0 ? hadOpen : had.IndexOf(" : ", StringComparison.Ordinal))];
                if (hadName == "get_" + bare || hadName == "set_" + bare || hadOpen < 0 && hadName == bare) return had;
                if (hadName == name && (hadOpen < 0 || !method || had[..had.LastIndexOf(") : ", StringComparison.Ordinal)] == member[..member.LastIndexOf(") : ", StringComparison.Ordinal)])) return had;
            }
            return null;
        }

        /// <summary>Writing a thing meets the types it is written with; each must stand there too.</summary>
        void Meet(string written, Read.Type by)
        {
            List<string> met = CSharpNames.One.Met.ToList();
            CSharpNames.One.Met.Clear();
            foreach (string type in met)
            {
                // The game and a library are built apart, so neither can name the other's types.
                bool reached = real.TryGetValue(type, out Read.Type? shape) ? shape.From == by.From || !libraries.Contains(shape.From.Name) && !libraries.Contains(by.From.Name)
                    : have.ContainsKey(type) || type.StartsWith("System.", StringComparison.Ordinal);
                if (!reached) throw new CSharpNames.Unsaid();
            }
            foreach (string type in met.Where(real.ContainsKey)) Want(type);
        }

        bool Descends(string? type, string from)
        {
            for (; type != null; type = (real.GetValueOrDefault(type) ?? have.GetValueOrDefault(type))?.Base)
            {
                if (type == from) return true;
            }
            return false;
        }

        string Field(Read.Type of, FieldDefinitionHandle handle)
        {
            MetadataReader r = of.From.Reader;
            FieldDefinition field = r.GetFieldDefinition(handle);
            string type = field.DecodeSignature(CSharpNames.One, null), plain = field.DecodeSignature(PlainNames.One, null), name = r.GetString(field.Name);
            bool fixedOne = (field.Attributes & FieldAttributes.Static) != 0;
            // A picture of the game's own is not here to be read, and a Def it names in code is given its name and nothing else.
            string start = !fixedOne ? "" : plain == "UnityEngine.Texture2D" ? " = global::UnityEngine.Texture2D.NotHere"
                : Descends(plain, "Verse.Def") && of.Name.EndsWith("DefOf", StringComparison.Ordinal) ? " = new() { defName = \"" + name + "\" }" : "";
            return "public " + (fixedOne ? "static " : "") + type + " @" + name + start + ";";
        }

        string Limits(MetadataReader r, GenericParameterHandle handle)
        {
            GenericParameter p = r.GetGenericParameter(handle);
            bool ofMethod = p.Parent.Kind == HandleKind.MethodDefinition;
            var limits = new List<string>();
            bool value = (p.Attributes & GenericParameterAttributes.NotNullableValueTypeConstraint) != 0;
            if (value) limits.Add("struct");
            else if ((p.Attributes & GenericParameterAttributes.ReferenceTypeConstraint) != 0) limits.Add("class");
            foreach (GenericParameterConstraintHandle c in p.GetConstraints())
            {
                EntityHandle type = r.GetGenericParameterConstraint(c).Type;
                // An interface asked of a type is left out: a stand-in or a blank may not have it, and nothing here needs it.
                if (PlainNames.Of(r, type) is { } plain && real.TryGetValue(plain, out Read.Type? asked) && Kind(asked) == "interface") continue;
                string written;
                try { written = BaseWritten(r, type); }
                catch (CSharpNames.Unsaid) { continue; }   // "unmanaged", as metadata has it: struct says enough of it here
                if (written != "global::System.ValueType") limits.Add(written);
            }
            if (!value && (p.Attributes & GenericParameterAttributes.DefaultConstructorConstraint) != 0) limits.Add("new()");
            return limits.Count == 0 ? "" : " where " + (ofMethod ? "M" : "T") + p.Index + " : " + string.Join(", ", limits);
        }

        string Method(Read.Type of, MethodDefinitionHandle handle, bool inInterface)
        {
            MetadataReader r = of.From.Reader;
            MethodDefinition method = r.GetMethodDefinition(handle);
            MethodSignature<string> s = method.DecodeSignature(CSharpNames.One, null);
            string name = r.GetString(method.Name), kind = PlainNames.Name(r, r.GetTypeDefinition(of.Handle).Namespace, r.GetTypeDefinition(of.Handle).Name);
            if (s.ReturnType.StartsWith("ref ", StringComparison.Ordinal)) throw new CSharpNames.Unsaid();
            string given = string.Join(", ", s.ParameterTypes.Select((t, i) => t + " a" + i));
            string say = "global::Phobos.ModKit.Preview.Surface.Blank(\"" + of.Name + "." + name + "\");";
            // What a mod may override keeps its reach, or the mod's own would reach less far and be refused.
            string reach = (method.Attributes & MethodAttributes.MemberAccessMask) is MethodAttributes.Family or MethodAttributes.FamORAssem ? "protected internal" : "public";
            if (name == ".ctor") return reach + " " + Bare(of.Name) + "(" + given + ")" + BaseCall(of) + " { " + say + " }";
            string generic = s.GenericParameterCount == 0 ? "" : "<" + string.Join(", ", Enumerable.Range(0, s.GenericParameterCount).Select(i => "M" + i)) + ">";
            string limits = string.Concat(method.GetGenericParameters().Select(p => Limits(r, p)));
            bool fixedOne = (method.Attributes & MethodAttributes.Static) != 0;
            bool open = !fixedOne && !inInterface && (method.Attributes & MethodAttributes.Virtual) != 0 && (method.Attributes & MethodAttributes.Final) == 0 && Kind(of) == "class";
            return reach + " " + (fixedOne ? "static " : open ? "virtual " : "") + s.ReturnType + " @" + name + generic + "(" + given + ")" + limits + " { " + say + (s.ReturnType == "void" ? "" : " return " + Nothing(s.ReturnType) + ";") + " }";
        }

        static string Bare(string type) => type[(type.LastIndexOfAny(new[] { '.', '/' }) + 1)..].Split('`')[0];

        /// <summary>How to reach a base that cannot be made from nothing.</summary>
        string BaseCall(Read.Type of)
        {
            if (Kind(of) != "class" || of.Base == null || !have.TryGetValue(of.Base, out Read.Type? standIn)) return "";
            List<string> ways = standIn.Members.Keys.Where(m => m.StartsWith(".ctor(", StringComparison.Ordinal)).ToList();
            if (ways.Count == 0 || ways.Any(w => w.StartsWith(".ctor()", StringComparison.Ordinal))) return "";
            int takes = ways[0].Count(c => c == ',') + 1;
            return " : base(" + string.Join(", ", Enumerable.Repeat("default!", takes)) + ")";
        }

        static string Kind(Read.Type type)
        {
            TypeDefinition d = type.From.Reader.GetTypeDefinition(type.Handle);
            return (d.Attributes & TypeAttributes.Interface) != 0 ? "interface" : type.Base == "System.Enum" ? "enum" : type.Base == "System.ValueType" ? "struct" : type.Base == "System.MulticastDelegate" ? "delegate" : "class";
        }

        internal string Source(string assembly)
        {
            var text = new StringBuilder("// Written by screen-preview from what the mods ask for and the shapes of the reference assemblies. Not kept in any repository.\n#nullable disable\n#pragma warning disable\n");
            foreach ((string name, SortedSet<string> members) in wanted)
            {
                Read.Type type = real[name];
                if (type.From.Name != assembly) continue;
                try
                {
                    text.Append(Written(type, members));
                }
                catch (CSharpNames.Unsaid)
                {
                    Left.Add(name + ": cannot be written in C#");
                }
            }
            return text.ToString();
        }

        string Written(Read.Type type, SortedSet<string> members)
        {
            MetadataReader r = type.From.Reader;
            TypeDefinition d = r.GetTypeDefinition(type.Handle);
            bool ours = have.ContainsKey(type.Name);
            string kind = Kind(type), bare = Bare(type.Name);
            int outerCount = d.GetDeclaringType().IsNil ? 0 : r.GetTypeDefinition(d.GetDeclaringType()).GetGenericParameters().Count;
            List<GenericParameterHandle> own = d.GetGenericParameters().Skip(outerCount).ToList();
            string generic = own.Count == 0 ? "" : "<" + string.Join(", ", own.Select(p => "T" + r.GetGenericParameter(p).Index)) + ">";
            // A hand-written part names its own type parameters, and all parts must agree.
            if (ours && own.Count > 0) generic = "<" + string.Join(", ", HandNames(type.Name).Skip(outerCount)) + ">";
            string limits = ours ? "" : string.Concat(own.Select(p => Limits(r, p)));
            var body = new StringBuilder();
            string head;
            if (kind == "enum")
            {
                string under = r.GetFieldDefinition(d.GetFields().First(f => r.GetString(r.GetFieldDefinition(f).Name) == "value__")).DecodeSignature(CSharpNames.One, null);
                head = "public enum " + bare + " : " + under;
                foreach (FieldDefinitionHandle f in d.GetFields())
                {
                    FieldDefinition field = r.GetFieldDefinition(f);
                    if (field.GetDefaultValue().IsNil) continue;
                    Constant constant = r.GetConstant(field.GetDefaultValue());
                    body.Append("    @").Append(r.GetString(field.Name)).Append(" = ").Append(r.GetBlobReader(constant.Value).ReadConstant(constant.TypeCode)).Append(",\n");
                }
            }
            else if (kind == "delegate")
            {
                MethodDefinition invoke = d.GetMethods().Select(r.GetMethodDefinition).First(m => r.GetString(m.Name) == "Invoke");
                MethodSignature<string> s = invoke.DecodeSignature(CSharpNames.One, null);
                return Within(type, "public delegate " + s.ReturnType + " " + bare + generic + "(" + string.Join(", ", s.ParameterTypes.Select((t, i) => t + " a" + i)) + ")" + limits + ";\n");
            }
            else
            {
                bool still = (d.Attributes & (TypeAttributes.Abstract | TypeAttributes.Sealed)) == (TypeAttributes.Abstract | TypeAttributes.Sealed);
                // What descends from a stand-in with something left open cannot be whole here, so it is never made, only descended from.
                string way = ours || kind != "class" ? "" : still ? "static " : (d.Attributes & TypeAttributes.Abstract) != 0 || LeavesOpen(type.Base) ? "abstract " : "";
                List<Carried> carried = ours ? [] : carries.GetValueOrDefault(type.Name) ?? [];
                List<string> above = ours || kind != "class" || still || type.Base is null or "System.Object" ? [] : [BaseWritten(r, d.BaseType)];
                above.AddRange(carried.Select(c => c.Written));
                string from = above.Count == 0 ? "" : " : " + string.Join(", ", above);
                head = "public " + way + "partial " + kind + " " + bare + generic + from + limits;
                foreach (string member in members)
                {
                    EntityHandle handle = type.Members[member];
                    string written = handle.Kind == HandleKind.FieldDefinition ? Field(type, (FieldDefinitionHandle)handle) : Method(type, (MethodDefinitionHandle)handle, kind == "interface");
                    body.Append("    ").Append(ours ? Renamed(written, type.Name) : written).Append('\n');
                }
                if (kind != "interface") foreach (string answer in carried.SelectMany(c => Answers(type, c))) body.Append("    ").Append(answer).Append('\n');
                if (!ours && kind == "class" && !still && !members.Any(m => m.StartsWith(".ctor()", StringComparison.Ordinal))) body.Append("    protected internal ").Append(bare).Append("()").Append(BaseCall(type)).Append(" { }\n");
            }
            return Within(type, head + "\n{\n" + body + "}\n");
        }

        static string BaseWritten(MetadataReader r, EntityHandle handle, string[]? with = null) => handle.Kind switch
        {
            HandleKind.TypeDefinition => CSharpNames.One.GetTypeFromDefinition(r, (TypeDefinitionHandle)handle, 0),
            HandleKind.TypeReference => CSharpNames.One.GetTypeFromReference(r, (TypeReferenceHandle)handle, 0),
            _ => r.GetTypeSpecification((TypeSpecificationHandle)handle).DecodeSignature(CSharpNames.One, with),
        };

        bool LeavesOpen(string? type)
        {
            for (; type != null; type = (have.GetValueOrDefault(type) ?? real.GetValueOrDefault(type))?.Base)
            {
                if (!have.TryGetValue(type, out Read.Type? standIn)) continue;
                MetadataReader r = standIn.From.Reader;
                if (r.GetTypeDefinition(standIn.Handle).GetMethods().Any(m => (r.GetMethodDefinition(m).Attributes & MethodAttributes.Abstract) != 0)) return true;
            }
            return false;
        }

        IEnumerable<string> HandNames(string type)
        {
            Read.Type standIn = have[type];
            MetadataReader r = standIn.From.Reader;
            return r.GetTypeDefinition(standIn.Handle).GetGenericParameters().Select(p => r.GetString(r.GetGenericParameter(p).Name));
        }

        string Renamed(string written, string type)
        {
            int i = 0;
            foreach (string name in HandNames(type)) written = System.Text.RegularExpressions.Regex.Replace(written, @"\bT" + i++ + @"\b", name);
            return written;
        }

        /// <summary>Puts a type inside its namespace and the types it lies in.</summary>
        string Within(Read.Type type, string text)
        {
            string[] steps = type.Name.Split('/');
            string outer = string.Join('/', steps[..^1]);
            for (int i = steps.Length - 2; i >= 0; i--)
            {
                Read.Type at = real[string.Join('/', steps[..(i + 1)])];
                MetadataReader r = at.From.Reader;
                List<string> names = have.ContainsKey(at.Name) ? HandNames(at.Name).ToList() : r.GetTypeDefinition(at.Handle).GetGenericParameters().Select(p => "T" + r.GetGenericParameter(p).Index).ToList();
                text = "public partial " + Kind(at) + " " + Bare(at.Name) + (names.Count == 0 ? "" : "<" + string.Join(", ", names) + ">") + "\n{\n" + text + "}\n";
            }
            int dot = steps[0].LastIndexOf('.');
            return dot < 0 ? text : "namespace " + steps[0][..dot] + "\n{\n" + text + "}\n";
        }
    }
}
