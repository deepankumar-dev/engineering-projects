from models.user import Model


class Session(Model):
    def __init__(self, token):
        self.token = token

    def save(self):
        pass
