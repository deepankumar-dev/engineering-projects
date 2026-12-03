from models.user import User


class FakeApp:
    def route(self, path):
        def decorator(func):
            return func
        return decorator


app = FakeApp()


@app.route("/users")
def handle_request():
    return User("demo").name
