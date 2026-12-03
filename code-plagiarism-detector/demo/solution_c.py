"""
Prime checker.

This module figures out if an integer counts as a prime number by testing
possible factors up to its square root. Written independently, or so it
claims -- see the README for why the tool disagrees.
"""


def determine_if_prime(candidate_value):

    if candidate_value < 2:

        return False

    for possible_factor in range(2, int(candidate_value ** 0.5) + 1):

        if candidate_value % possible_factor == 0:

            return False

    return True


if __name__ == "__main__":

    for current_number in range(1, 30):

        if determine_if_prime(current_number):

            print(current_number)
