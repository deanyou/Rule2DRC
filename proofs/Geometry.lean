import Std
theorem closeGap (a b d : Int) (h : b - a < d) :
    0 < d - (b - a) ∧ b + (d - (b - a)) - a = d := by omega

theorem enclosure (l r x y d : Int) (left : x - l ≥ d)
    (right : r - y ≥ d) : r - l ≥ y - x + 2*d := by omega

#print axioms closeGap
#print axioms enclosure
