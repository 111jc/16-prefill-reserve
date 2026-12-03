import Reserve

def main : IO Unit := do
  for f in [:13] do
    for d in [:9] do
      for r in [:9] do
        for a in [:10] do
          let choice := Reserve.pick f d r [a, a / 2, 1, 0]
          IO.println s!"{f},{d},{r},{a},{Reserve.admissible f d a r},{choice}"

