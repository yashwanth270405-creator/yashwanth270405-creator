from generate import streaks

def days(*counts):
    return [{"contributionCount": c} for c in counts]

assert streaks(days(1, 1, 0, 1, 1, 1, 0)) == (3, 3)  # empty today keeps the streak
assert streaks(days(1, 0, 0)) == (0, 1)
assert streaks(days(0, 1, 1)) == (2, 2)
print("streak tests pass")
