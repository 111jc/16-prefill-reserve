import Std.Tactic

namespace Reserve

/-- Blocks are indivisible and one scheduler owns this snapshot until commit. -/
def admissible (free decode extra held : Nat) : Bool :=
  decide (decode + extra + held ≤ free)

/-- Iterate in descending order; the returned candidate may have zero extra page cost. -/
def pick (free decode held : Nat) (charges : List Nat) : Nat :=
  match charges with
  | [] => 0
  | a :: rest => if admissible free decode a held then a else pick free decode held rest

theorem pickedFits (free decode held : Nat) (h : decode + held ≤ free) (xs : List Nat) :
    decode + pick free decode held xs + held ≤ free := by
  induction xs with
  | nil => simpa [pick] using h
  | cons a rest ih =>
    simp only [pick]
    split
    next ok => simpa [admissible] using ok
    next _ => exact ih

theorem currentBatch (capacity used free decode held : Nat)
    (snapshot : used + free = capacity) (base : decode + held ≤ free) (xs : List Nat) :
    used + decode + pick free decode held xs ≤ capacity ∧
    held ≤ capacity - (used + decode + pick free decode held xs) := by
  have budget := pickedFits free decode held base xs
  omega

/-- A future request can need more blocks even after a legal current action. -/
example : admissible 2 1 1 0 = true ∧ 2 < 1 + 1 + 1 := by decide

#print axioms pickedFits
#print axioms currentBatch

end Reserve

