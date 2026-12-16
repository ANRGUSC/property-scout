-- A separate abstract proof control. No project code or CVE is modeled.
namespace PrintJob
inductive Phase where
  | waiting | ready | complete
  deriving DecidableEq

open Phase

def tick : Phase → Phase
  | waiting => ready
  | ready => complete
  | complete => complete

def run : Nat → Phase
  | 0 => waiting
  | n + 1 => tick (run n)

def prints (n : Nat) := run n = ready ∧ run (n+1) = complete

theorem printGuard (n : Nat) (h : prints n) : run n = ready := h.1

theorem progress : run 2 = complete := rfl

theorem stable (n : Nat) (h : run n = complete) (k : Nat) :
    run (n + k) = complete := by
  induction k with
  | zero => exact h
  | succ k ih => change tick (run (n+k)) = complete
                 rw [ih]
                 rfl

theorem uniqueTime (n : Nat) (h : prints n) : n = 1 := by
  have hr := h.1
  cases n with
  | zero => change waiting = ready at hr
            contradiction
  | succ n =>
    cases n with
    | zero => rfl
    | succ n =>
      have hc : run (n + 2) = complete := by
        rw [Nat.add_comm]
        exact stable 2 progress n
      rw [hc] at hr
      contradiction

theorem once (n m : Nat) (a : prints n) (b : prints m) : n = m :=
  (uniqueTime n a).trans (uniqueTime m b).symm

#print axioms printGuard
#print axioms progress
#print axioms stable
#print axioms once
end PrintJob
