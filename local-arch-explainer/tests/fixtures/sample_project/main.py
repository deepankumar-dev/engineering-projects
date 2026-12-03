from routes.api import handle_request
from utils.helpers import log


def main():
    log("starting")
    handle_request()


if __name__ == "__main__":
    main()
