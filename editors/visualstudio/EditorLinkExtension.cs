namespace DThorga.EditorLink;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.VisualStudio.Extensibility;

/// <summary>D'thorga Editor Link: starts the kit's language server and tells D'thorga Companion where the editor is.</summary>
[VisualStudioContribution]
internal sealed class EditorLinkExtension : Extension
{
    public override ExtensionConfiguration ExtensionConfiguration => new()
    {
        Metadata = new(
            id: "DThorgaEditorLink.f8b89312-dfa9-4c78-857a-112800f6ceb1",
            version: this.ExtensionAssemblyVersion,
            publisherName: "Phobos A. D'thorga",
            displayName: "D'thorga Editor Link",
            description: "D'thorga Editor Link (dthorga): starts the D'thorga language server from phobos-modkit for game data files, "
                + "and links Visual Studio with D'thorga Companion: Follow along, and Open in D'thorga Companion.")
        {
            License = "LICENSE.txt",
            MoreInfo = "https://github.com/phobos-dthorga/phobos-modkit/blob/main/docs/editors.md",
            Tags = ["dthorga", "D'thorga", "modding", "language server"],
        },
    };

    protected override void InitializeServices(IServiceCollection serviceCollection)
    {
        base.InitializeServices(serviceCollection);

        // One link to the running server, shared by the provider, the caret listener and the command.
        serviceCollection.AddSingleton<ServerLink>();
    }
}
