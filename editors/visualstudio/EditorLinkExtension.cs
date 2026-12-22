namespace DThorga.EditorLink;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.VisualStudio.Extensibility;

/// <summary>D'thorga Editor Link: starts the kit's language server, tells D'thorga Companion where the editor is, and gives every action a button.</summary>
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
                + "and links Visual Studio with D'thorga Companion: Follow along, Open in D'thorga Companion, a D'thorga toolbar, "
                + "menus and the D'thorga: Here and D'thorga: Handoffs windows, so every action is a button.")
        {
            License = "LICENSE.txt",
            MoreInfo = "https://github.com/phobos-dthorga/phobos-modkit/blob/main/docs/editors.md",
            Tags = ["dthorga", "D'thorga", "modding", "language server"],
        },
    };

    protected override void InitializeServices(IServiceCollection serviceCollection)
    {
        base.InitializeServices(serviceCollection);

        // One link to the running server, shared by the provider, the caret listener and the commands.
        serviceCollection.AddSingleton<ServerLink>();

        // Every button's action, and the caret's last place for the D'thorga: Here window and Go back.
        serviceCollection.AddSingleton<Navigator>();
    }
}
