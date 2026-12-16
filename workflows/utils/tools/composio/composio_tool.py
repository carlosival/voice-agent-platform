class ComposioSessionTool:

    def __init__(self, session, slug: str):
        self.session = session
        self.slug = slug

    def forward(self, **args):

        return self.session.execute(
            tool_slug=self.slug,
            arguments=args,
        )