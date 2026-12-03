import csv
import sys
from policy import fits
rows = 0
for f, d, h, a, ok, pick in csv.reader(sys.stdin):
    f, d, h, a = map(int,(f,d,h,a))
    assert fits(f,d,a,h) == (ok == "true")
    assert next((v for v in (a,a//2,1,0) if fits(f,d,v,h)),0) == int(pick)
    rows += 1
assert rows == 13*9*9*10
print(f"{rows} Lean/Python guard and choice comparisons passed.")

