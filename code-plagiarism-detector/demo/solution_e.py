def is_prime(n):
    """Sieve-based membership check against a precomputed prime set."""
    if n < 2:
        return False
    sieve = [True] * (n + 1)
    sieve[0] = False
    if n >= 1:
        sieve[1] = False
    p = 2
    while p * p <= n:
        if sieve[p]:
            for multiple in range(p * p, n + 1, p):
                sieve[multiple] = False
        p += 1
    return sieve[n]


class PrimeReporter:
    def __init__(self, upper_limit):
        self.upper_limit = upper_limit

    def report(self):
        found = []
        for candidate in range(2, self.upper_limit):
            if is_prime(candidate):
                found.append(candidate)
        return found


if __name__ == "__main__":
    reporter = PrimeReporter(30)
    print(reporter.report())
