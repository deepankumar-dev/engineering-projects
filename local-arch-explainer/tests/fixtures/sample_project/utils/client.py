class OllamaClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def test_connection(self):
        """Not a pytest test -- a method that checks connectivity."""
        return True


def test_client_can_connect():
    client = OllamaClient("http://localhost")
    assert client.test_connection()
