from app import agent, models


class Chat:
    """A customer talking to the agent, with the fake TMS behind it."""

    def __init__(self, tms, api_key="key-a", source="console", **ndr):
        self.tms, self.api_key = tms, api_key
        self.ndr = models.save_ndr(models.save_tenant(api_key).id, tms.add_ndr(api_key, **ndr))
        conversation, self.opening = agent.start_conversation(self.ndr, source, tms.clock)
        self.id = conversation.id

    def say(self, *texts):
        """Send the messages one by one. Returns the last reply, or "" for silence."""
        for text in texts:
            answers = agent.handle_message(self.id, text, self.tms.client(self.api_key))
            assert len(answers) <= 1
        return answers[0] if answers else ""

    @property
    def row(self):
        with models.Session() as session:
            return session.get_one(models.Conversation, self.id)

    @property
    def state(self):
        return self.row.state

    @property
    def writes(self):
        """What the TMS really did: [(action, body)]"""
        return [(action, body) for key, awb, action, body in self.tms.done if awb == self.ndr.awb]
