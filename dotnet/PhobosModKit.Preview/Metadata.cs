using System.Collections.Immutable;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

namespace Phobos.ModKit.Preview;

/// <summary>Writes types as metadata names them, so a member one assembly asks for can be matched with one another assembly has.</summary>
sealed class PlainNames : ISignatureTypeProvider<string, object?>
{
    internal static readonly PlainNames One = new();

    internal static string Name(MetadataReader r, StringHandle space, StringHandle name) => space.IsNil ? r.GetString(name) : r.GetString(space) + "." + r.GetString(name);

    internal static string Of(MetadataReader r, TypeDefinitionHandle handle)
    {
        TypeDefinition type = r.GetTypeDefinition(handle);
        TypeDefinitionHandle outer = type.GetDeclaringType();
        return outer.IsNil ? Name(r, type.Namespace, type.Name) : Of(r, outer) + "/" + r.GetString(type.Name);
    }

    internal static string Of(MetadataReader r, TypeReferenceHandle handle)
    {
        TypeReference type = r.GetTypeReference(handle);
        return type.ResolutionScope.Kind == HandleKind.TypeReference ? Of(r, (TypeReferenceHandle)type.ResolutionScope) + "/" + r.GetString(type.Name) : Name(r, type.Namespace, type.Name);
    }

    /// <summary>The name of the type a handle stands for, without what it is made with where it is generic.</summary>
    internal static string? Of(MetadataReader r, EntityHandle handle) => handle.Kind switch
    {
        HandleKind.TypeDefinition => Of(r, (TypeDefinitionHandle)handle),
        HandleKind.TypeReference => Of(r, (TypeReferenceHandle)handle),
        HandleKind.TypeSpecification => r.GetTypeSpecification((TypeSpecificationHandle)handle).DecodeSignature(One, null).Split('<')[0],
        _ => null,
    };

    internal static string Written(MethodSignature<string> s) => "(" + string.Join(", ", s.ParameterTypes) + ") : " + s.ReturnType;

    public string GetPrimitiveType(PrimitiveTypeCode code) => code.ToString();
    public string GetTypeFromDefinition(MetadataReader r, TypeDefinitionHandle handle, byte kind) => Of(r, handle);
    public string GetTypeFromReference(MetadataReader r, TypeReferenceHandle handle, byte kind) => Of(r, handle);
    public string GetTypeFromSpecification(MetadataReader r, object? context, TypeSpecificationHandle handle, byte kind) => r.GetTypeSpecification(handle).DecodeSignature(this, context);
    public string GetGenericInstantiation(string type, ImmutableArray<string> arguments) => type + "<" + string.Join(", ", arguments) + ">";
    public string GetArrayType(string type, ArrayShape shape) => type + "[" + new string(',', shape.Rank - 1) + "]";
    public string GetSZArrayType(string type) => type + "[]";
    public string GetByReferenceType(string type) => type + "&";
    public string GetPointerType(string type) => type + "*";
    public string GetPinnedType(string type) => type;
    public string GetGenericMethodParameter(object? context, int index) => "!!" + index;
    public string GetGenericTypeParameter(object? context, int index) => "!" + index;
    public string GetModifiedType(string modifier, string type, bool required) => type;
    public string GetFunctionPointerType(MethodSignature<string> signature) => "method" + Written(signature);
}

/// <summary>Writes types as C# reads them. What C# source cannot say is refused, and its member is then left out.</summary>
sealed class CSharpNames : ISignatureTypeProvider<string, object?>
{
    internal sealed class Unsaid : Exception;
    internal static readonly CSharpNames One = new();
    /// <summary>The types met while writing, by their metadata names.</summary>
    internal readonly HashSet<string> Met = new();
    /// <summary>What the generic type written last is made with: after a whole one is written, its own.</summary>
    internal string[] With { get; private set; } = [];

    static string Spelled(string plain) => "global::" + plain.Replace('/', '.');

    public string GetPrimitiveType(PrimitiveTypeCode code) => code switch
    {
        PrimitiveTypeCode.Boolean => "bool", PrimitiveTypeCode.Byte => "byte", PrimitiveTypeCode.SByte => "sbyte", PrimitiveTypeCode.Char => "char", PrimitiveTypeCode.Int16 => "short",
        PrimitiveTypeCode.UInt16 => "ushort", PrimitiveTypeCode.Int32 => "int", PrimitiveTypeCode.UInt32 => "uint", PrimitiveTypeCode.Int64 => "long", PrimitiveTypeCode.UInt64 => "ulong",
        PrimitiveTypeCode.Single => "float", PrimitiveTypeCode.Double => "double", PrimitiveTypeCode.String => "string", PrimitiveTypeCode.Object => "object", PrimitiveTypeCode.Void => "void",
        PrimitiveTypeCode.IntPtr => "nint", PrimitiveTypeCode.UIntPtr => "nuint", _ => throw new Unsaid(),
    };

    string Meet(string plain)
    {
        Met.Add(plain);
        return Spelled(plain);
    }

    public string GetTypeFromDefinition(MetadataReader r, TypeDefinitionHandle handle, byte kind) => Meet(PlainNames.Of(r, handle));
    public string GetTypeFromReference(MetadataReader r, TypeReferenceHandle handle, byte kind) => Meet(PlainNames.Of(r, handle));
    public string GetTypeFromSpecification(MetadataReader r, object? context, TypeSpecificationHandle handle, byte kind) => r.GetTypeSpecification(handle).DecodeSignature(this, context);

    public string GetGenericInstantiation(string type, ImmutableArray<string> arguments)
    {
        With = [.. arguments];
        // Outer`1.Inner`2 takes its own arguments at each step.
        int next = 0;
        return string.Join('.', type.Split('.').Select(step =>
        {
            int tick = step.IndexOf('`');
            if (tick < 0) return step;
            int count = int.Parse(step[(tick + 1)..]);
            string with = step[..tick] + "<" + string.Join(", ", arguments.Skip(next).Take(count)) + ">";
            next += count;
            return with;
        }));
    }

    public string GetArrayType(string type, ArrayShape shape) => type + "[" + new string(',', shape.Rank - 1) + "]";
    public string GetSZArrayType(string type) => type + "[]";
    public string GetByReferenceType(string type) => "ref " + type;
    public string GetPointerType(string type) => throw new Unsaid();
    public string GetPinnedType(string type) => throw new Unsaid();
    public string GetGenericMethodParameter(object? context, int index) => "M" + index;
    /// <summary>A type's own parameter, or what stands in its place where the context says what the type is made with.</summary>
    public string GetGenericTypeParameter(object? context, int index) => context is string[] with ? with[index] : "T" + index;
    public string GetModifiedType(string modifier, string type, bool required) => required ? throw new Unsaid() : type;
    public string GetFunctionPointerType(MethodSignature<string> signature) => throw new Unsaid();
}

/// <summary>One assembly's types and members, read from its metadata; the assembly is never loaded.</summary>
sealed class Read : IDisposable
{
    internal sealed record Type(Read From, TypeDefinitionHandle Handle, string Name, string? Base, Dictionary<string, EntityHandle> Members);

    readonly PEReader pe;
    internal MetadataReader Reader { get; }
    internal string Name { get; }
    internal Dictionary<string, Type> Types { get; } = new();

    internal Read(string path)
    {
        pe = new PEReader(new MemoryStream(File.ReadAllBytes(path)));
        Reader = pe.GetMetadataReader();
        Name = Reader.GetString(Reader.GetAssemblyDefinition().Name);
        foreach (TypeDefinitionHandle handle in Reader.TypeDefinitions)
        {
            TypeDefinition type = Reader.GetTypeDefinition(handle);
            var members = new Dictionary<string, EntityHandle>();
            foreach (MethodDefinitionHandle m in type.GetMethods())
            {
                MethodDefinition method = Reader.GetMethodDefinition(m);
                members.TryAdd(Reader.GetString(method.Name) + PlainNames.Written(method.DecodeSignature(PlainNames.One, null)), m);
            }
            foreach (FieldDefinitionHandle f in type.GetFields())
            {
                FieldDefinition field = Reader.GetFieldDefinition(f);
                members.TryAdd(Reader.GetString(field.Name) + " : " + field.DecodeSignature(PlainNames.One, null), f);
            }
            string name = PlainNames.Of(Reader, handle);
            Types[name] = new Type(this, handle, name, type.BaseType.IsNil ? null : PlainNames.Of(Reader, type.BaseType), members);
        }
    }

    public void Dispose() => pe.Dispose();
}
