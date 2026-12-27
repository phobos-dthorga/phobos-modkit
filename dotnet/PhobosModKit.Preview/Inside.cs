using System.Reflection;

namespace Phobos.ModKit.Preview;

/// <summary>Reaches what a mod keeps to itself, so a scene can set up a state that takes hours of play to come to.</summary>
public static class Inside
{
    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

    static T First<T>(object on, string name, Func<Type, T?> look) where T : class
    {
        for (Type? type = on as Type ?? on.GetType(); type != null; type = type.BaseType)
        {
            if (look(type) is { } found) return found;
        }
        throw new MissingMemberException((on as Type ?? on.GetType()).FullName, name);
    }

    static object? Of(object on) => on is Type ? null : on;

    /// <param name="on">The object, or its type for what is static.</param>
    public static T Get<T>(object on, string field) => (T)First(on, field, t => t.GetField(field, Any)).GetValue(Of(on))!;

    public static void Set(object on, string field, object? value) => First(on, field, t => t.GetField(field, Any)).SetValue(Of(on), value);

    /// <summary>Calls the method of this name that takes this many arguments.</summary>
    public static object? Call(object on, string method, params object?[] with)
    {
        MethodInfo found = First(on, method, t => t.GetMethods(Any).FirstOrDefault(m => m.Name == method && m.GetParameters().Length == with.Length));
        try
        {
            return found.Invoke(Of(on), with);
        }
        catch (TargetInvocationException e) when (e.InnerException != null)
        {
            System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(e.InnerException).Throw();
            throw;
        }
    }
}
