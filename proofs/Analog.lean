import Std

-- Reduced constraints of examples/analog_joint.yaml. Distances are integer DBU.
def Domain (t r b w v : Int) : Prop :=
  (t = 0 ∨ t = 2 ∨ t = 4) ∧ (r = 0 ∨ r = 3) ∧
  (b = 0 ∨ b = 1) ∧ (w = 0 ∨ w = 2) ∧ (v = 0 ∨ v = 3)

def Rules (t r b w v : Int) : Prop :=
  14-t ≤ 10+2 ∧ 10 ≤ 16-t+2 ∧
  21-r+2 ≤ 20 ∧ 17 ≤ 21-r ∧
  5+(16-b) = 20 ∧ 15-b-6 ≥ 2 ∧
  5+15 = 16-b+5 ∧
  28+w ≥ 29+1 ∧ 31 = 34-v ∧ 29+1 ≤ 34-v ∧ 36-v+1 ≤ 35 ∧
  (34 : Int)+1 ≤ 35

theorem repaired : Domain 2 3 1 2 3 ∧ Rules 2 3 1 2 3 := by
  unfold Domain Rules
  omega

theorem minimum (t r b w v : Int) (d : Domain t r b w v) (h : Rules t r b w v) :
    t+r+b+w+v ≥ 11 ∧
    (t+r+b+w+v = 11 → t = 2 ∧ r = 3 ∧ b = 1 ∧ w = 2 ∧ v = 3) ∧ t ≤ 4 := by
  unfold Domain at d
  unfold Rules at h
  omega

theorem preserveSpacing (left right dx dy gap : Int)
    (ok : left + gap ≤ right) (safe : dx ≤ dy) :
    left + dx + gap ≤ right + dy := by omega

theorem preserveCentroid (a b c d x y u v : Int)
    (ok : a+b=c+d) (balanced : x+y=u+v) :
    a+x+(b+y)=c+u+(d+v) := by omega

#print axioms repaired
#print axioms minimum
#print axioms preserveSpacing
#print axioms preserveCentroid
