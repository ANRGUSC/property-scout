import Extracted
open kernel Action
deriving instance DecidableEq for State
deriving instance DecidableEq for Action
set_option linter.unusedVariables false
set_option maxHeartbeats 16000000
set_option maxRecDepth 10000
def startState : State := ⟨0#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩
structure Execution (d : Bool) where
  s : Nat → State
  a : Nat → Action
  start : s 0 = startState
  valid : ∀ i, step d (s i) (a i) = some (some (s (i+1)))
def enabled (d : Bool) (s : State) (a : Action) : Bool :=
  ((step d s a).bind id).isSome

namespace Base
def region : List State := [
  ⟨0#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨1#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨0#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨2#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨1#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨2#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨2#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩,
  ⟨2#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩,
  ⟨2#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩]
def actions := [Idle, Tick, BuyerFunds, SellerFunds, BuyerApproves, Refund]
-- G ([escrow=10] → ([enabled(do BuyerApproves)] ∧ [enabled(do Idle)]))
def claim_e6eb4ccb461733 (s : State) (a : Action) (t : State) : Bool :=
  (!(s.escrow.val == 10) || ((enabled false s BuyerApproves) && (enabled false s Idle)))
-- G (([escrow=10] ∧ ¬ [time=2]) → ([enabled(do BuyerApproves)] ∧ [enabled(do Tick)]))
def claim_f6084cdba9404b (s : State) (a : Action) (t : State) : Bool :=
  (!((s.escrow.val == 10) && (!(s.time.val == 2))) || ((enabled false s BuyerApproves) && (enabled false s Tick)))
-- G (¬ [buyer=true] → ([enabled(do BuyerFunds)] ∧ [enabled(do Idle)]))
def claim_e59304d95d02d9 (s : State) (a : Action) (t : State) : Bool :=
  (!(!(s.buyer == true)) || ((enabled false s BuyerFunds) && (enabled false s Idle)))
-- G ((¬ [buyer=true] ∧ ¬ [escrow=5]) → ([enabled(do BuyerFunds)] ∧ [enabled(do SellerFunds)]))
def claim_6cd7311c4f3848 (s : State) (a : Action) (t : State) : Bool :=
  (!((!(s.buyer == true)) && (!(s.escrow.val == 5))) || ((enabled false s BuyerFunds) && (enabled false s SellerFunds)))
-- G ((¬ [buyer=true] ∧ ¬ [time=2]) → ([enabled(do BuyerFunds)] ∧ [enabled(do Tick)]))
def claim_77d46bb56a05a3 (s : State) (a : Action) (t : State) : Bool :=
  (!((!(s.buyer == true)) && (!(s.time.val == 2))) || ((enabled false s BuyerFunds) && (enabled false s Tick)))
-- G (¬ [seller=true] → ([enabled(do Idle)] ∧ [enabled(do SellerFunds)]))
def claim_7fa6d8b6f88e97 (s : State) (a : Action) (t : State) : Bool :=
  (!(!(s.seller == true)) || ((enabled false s Idle) && (enabled false s SellerFunds)))
-- G (¬ [time=2] → ([enabled(do Idle)] ∧ [enabled(do Tick)]))
def claim_0396a979b39b32 (s : State) (a : Action) (t : State) : Bool :=
  (!(!(s.time.val == 2)) || ((enabled false s Idle) && (enabled false s Tick)))
-- G ((¬ [seller=true] ∧ ¬ [time=2]) → ([enabled(do SellerFunds)] ∧ [enabled(do Tick)]))
def claim_aaf9faa4a6dfa8 (s : State) (a : Action) (t : State) : Bool :=
  (!((!(s.seller == true)) && (!(s.time.val == 2))) || ((enabled false s SellerFunds) && (enabled false s Tick)))
-- G ([do BuyerApproves] → X [buyer_paid=3])
def claim_02c29c232078dc (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.buyer_paid.val == 3))
-- G ([do BuyerApproves] → X ¬ [escrow=10])
def claim_102cffa3553d3e (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (!(t.escrow.val == 10)))
-- G ([do BuyerApproves] → X [outcome=1])
def claim_bf26b7c8d37823 (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.outcome.val == 1))
-- G ([do BuyerApproves] → X [seller_paid=7])
def claim_5ed5aa5a375349 (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.seller_paid.val == 7))
-- G ([do BuyerFunds] → X [buyer=true])
def claim_a2894ed3d1bb2d (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerFunds) || (t.buyer == true))
-- G ([do SellerFunds] → X [seller=true])
def claim_76f3486899f2fd (s : State) (a : Action) (t : State) : Bool :=
  (!(a == SellerFunds) || (t.seller == true))

def holds (s : State) (a : Action) (t : State) : Bool :=
  claim_e6eb4ccb461733 s a t &&
  claim_f6084cdba9404b s a t &&
  claim_e59304d95d02d9 s a t &&
  claim_6cd7311c4f3848 s a t &&
  claim_77d46bb56a05a3 s a t &&
  claim_7fa6d8b6f88e97 s a t &&
  claim_0396a979b39b32 s a t &&
  claim_aaf9faa4a6dfa8 s a t &&
  claim_02c29c232078dc s a t &&
  claim_102cffa3553d3e s a t &&
  claim_bf26b7c8d37823 s a t &&
  claim_5ed5aa5a375349 s a t &&
  claim_a2894ed3d1bb2d s a t &&
  claim_76f3486899f2fd s a t
def checkEdge (s : State) (a : Action) : Bool :=
  match step false s a with
  | none => false
  | some none => true
  | some (some t) => decide (t ∈ region) && holds s a t
theorem closed : startState ∈ region ∧ ∀ s ∈ region, ∀ a ∈ actions, checkEdge s a = true := by
  decide +kernel
variable (r : Execution false)
theorem advance (i : Nat) (ih : r.s i ∈ region) :
    r.s (i+1) ∈ region ∧ holds (r.s i) (r.a i) (r.s (i+1)) = true := by
  have ha : r.a i ∈ actions := by cases r.a i <;> decide
  have h := closed.2 _ ih _ ha
  simpa [checkEdge, r.valid i, Bool.and_eq_true] using h
theorem reached (i : Nat) : r.s i ∈ region := by
  induction i with
  | zero => rw [r.start]; exact closed.1
  | succ i ih => exact (advance r i ih).1

theorem proof_claim_e6eb4ccb461733 (i : Nat) :
    claim_e6eb4ccb461733 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1
#print axioms proof_claim_e6eb4ccb461733

theorem proof_claim_f6084cdba9404b (i : Nat) :
    claim_f6084cdba9404b (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_f6084cdba9404b

theorem proof_claim_e59304d95d02d9 (i : Nat) :
    claim_e59304d95d02d9 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_e59304d95d02d9

theorem proof_claim_6cd7311c4f3848 (i : Nat) :
    claim_6cd7311c4f3848 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_6cd7311c4f3848

theorem proof_claim_77d46bb56a05a3 (i : Nat) :
    claim_77d46bb56a05a3 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_77d46bb56a05a3

theorem proof_claim_7fa6d8b6f88e97 (i : Nat) :
    claim_7fa6d8b6f88e97 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_7fa6d8b6f88e97

theorem proof_claim_0396a979b39b32 (i : Nat) :
    claim_0396a979b39b32 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.2
#print axioms proof_claim_0396a979b39b32

theorem proof_claim_aaf9faa4a6dfa8 (i : Nat) :
    claim_aaf9faa4a6dfa8 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.2
#print axioms proof_claim_aaf9faa4a6dfa8

theorem proof_claim_02c29c232078dc (i : Nat) :
    claim_02c29c232078dc (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.2
#print axioms proof_claim_02c29c232078dc

theorem proof_claim_102cffa3553d3e (i : Nat) :
    claim_102cffa3553d3e (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.2
#print axioms proof_claim_102cffa3553d3e

theorem proof_claim_bf26b7c8d37823 (i : Nat) :
    claim_bf26b7c8d37823 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.2
#print axioms proof_claim_bf26b7c8d37823

theorem proof_claim_5ed5aa5a375349 (i : Nat) :
    claim_5ed5aa5a375349 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.2
#print axioms proof_claim_5ed5aa5a375349

theorem proof_claim_a2894ed3d1bb2d (i : Nat) :
    claim_a2894ed3d1bb2d (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.2
#print axioms proof_claim_a2894ed3d1bb2d

theorem proof_claim_76f3486899f2fd (i : Nat) :
    claim_76f3486899f2fd (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.2
#print axioms proof_claim_76f3486899f2fd

end Base
namespace Deadline
def region : List State := [
  ⟨0#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨1#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨0#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨2#u8,false,false,0#u8,0#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨1#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨2#u8,true,false,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨2#u8,false,true,0#u8,5#u8,0#u8,0#u8⟩,
  ⟨0#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩,
  ⟨2#u8,true,false,2#u8,0#u8,5#u8,0#u8⟩,
  ⟨2#u8,true,true,0#u8,10#u8,0#u8,0#u8⟩,
  ⟨1#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩,
  ⟨2#u8,false,true,2#u8,0#u8,0#u8,5#u8⟩,
  ⟨2#u8,true,true,2#u8,0#u8,5#u8,5#u8⟩,
  ⟨2#u8,true,true,1#u8,0#u8,3#u8,7#u8⟩]
def actions := [Idle, Tick, BuyerFunds, SellerFunds, BuyerApproves, Refund]
-- G (([buyer_paid=5] → ([buyer=true] ∧ [outcome=2])) ∧ (([buyer=true] ∧ [outcome=2]) → [buyer_paid=5]))
def claim_885e77639a6209 (s : State) (a : Action) (t : State) : Bool :=
  ((!(s.buyer_paid.val == 5) || ((s.buyer == true) && (s.outcome.val == 2))) && (!((s.buyer == true) && (s.outcome.val == 2)) || (s.buyer_paid.val == 5)))
-- G (([seller_paid=5] → ([outcome=2] ∧ [seller=true])) ∧ (([outcome=2] ∧ [seller=true]) → [seller_paid=5]))
def claim_e8cdc1b1477d6b (s : State) (a : Action) (t : State) : Bool :=
  ((!(s.seller_paid.val == 5) || ((s.outcome.val == 2) && (s.seller == true))) && (!((s.outcome.val == 2) && (s.seller == true)) || (s.seller_paid.val == 5)))
-- G (([escrow=10] ∧ ¬ [time=2]) → ([enabled(do BuyerApproves)] ∧ [enabled(do Idle)]))
def claim_15da2e491b8126 (s : State) (a : Action) (t : State) : Bool :=
  (!((s.escrow.val == 10) && (!(s.time.val == 2))) || ((enabled true s BuyerApproves) && (enabled true s Idle)))
-- G ((([escrow=10] ∧ ¬ [time=1]) ∧ ¬ [time=2]) → ([enabled(do BuyerApproves)] ∧ [enabled(do Tick)]))
def claim_bcf6486d21745f (s : State) (a : Action) (t : State) : Bool :=
  (!(((s.escrow.val == 10) && (!(s.time.val == 1))) && (!(s.time.val == 2))) || ((enabled true s BuyerApproves) && (enabled true s Tick)))
-- G ((¬ [buyer=true] ∧ ¬ [time=2]) → ([enabled(do BuyerFunds)] ∧ [enabled(do Idle)]))
def claim_544e716887a293 (s : State) (a : Action) (t : State) : Bool :=
  (!((!(s.buyer == true)) && (!(s.time.val == 2))) || ((enabled true s BuyerFunds) && (enabled true s Idle)))
-- G (((¬ [buyer=true] ∧ ¬ [escrow=5]) ∧ ¬ [time=2]) → ([enabled(do BuyerFunds)] ∧ [enabled(do SellerFunds)]))
def claim_44a0bf7484f588 (s : State) (a : Action) (t : State) : Bool :=
  (!(((!(s.buyer == true)) && (!(s.escrow.val == 5))) && (!(s.time.val == 2))) || ((enabled true s BuyerFunds) && (enabled true s SellerFunds)))
-- G (((¬ [buyer=true] ∧ ¬ [time=1]) ∧ ¬ [time=2]) → ([enabled(do BuyerFunds)] ∧ [enabled(do Tick)]))
def claim_90333c40939f6a (s : State) (a : Action) (t : State) : Bool :=
  (!(((!(s.buyer == true)) && (!(s.time.val == 1))) && (!(s.time.val == 2))) || ((enabled true s BuyerFunds) && (enabled true s Tick)))
-- G ((¬ [seller=true] ∧ ¬ [time=2]) → ([enabled(do Idle)] ∧ [enabled(do SellerFunds)]))
def claim_7a6b4c9d5aa9d1 (s : State) (a : Action) (t : State) : Bool :=
  (!((!(s.seller == true)) && (!(s.time.val == 2))) || ((enabled true s Idle) && (enabled true s SellerFunds)))
-- G (¬ [time=2] → ([enabled(do Idle)] ∧ [enabled(do Tick)]))
def claim_0396a979b39b32 (s : State) (a : Action) (t : State) : Bool :=
  (!(!(s.time.val == 2)) || ((enabled true s Idle) && (enabled true s Tick)))
-- G (((¬ [seller=true] ∧ ¬ [time=1]) ∧ ¬ [time=2]) → ([enabled(do SellerFunds)] ∧ [enabled(do Tick)]))
def claim_066749d3bdf3af (s : State) (a : Action) (t : State) : Bool :=
  (!(((!(s.seller == true)) && (!(s.time.val == 1))) && (!(s.time.val == 2))) || ((enabled true s SellerFunds) && (enabled true s Tick)))
-- G ([do BuyerApproves] → X [buyer_paid=3])
def claim_02c29c232078dc (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.buyer_paid.val == 3))
-- G ([do BuyerApproves] → X ¬ [escrow=10])
def claim_102cffa3553d3e (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (!(t.escrow.val == 10)))
-- G ([do BuyerApproves] → X [outcome=1])
def claim_bf26b7c8d37823 (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.outcome.val == 1))
-- G ([do BuyerApproves] → X [seller_paid=7])
def claim_5ed5aa5a375349 (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerApproves) || (t.seller_paid.val == 7))
-- G ([do BuyerFunds] → X [buyer=true])
def claim_a2894ed3d1bb2d (s : State) (a : Action) (t : State) : Bool :=
  (!(a == BuyerFunds) || (t.buyer == true))
-- G ([do Refund] → X ¬ [escrow=10])
def claim_4f3e2984a6de04 (s : State) (a : Action) (t : State) : Bool :=
  (!(a == Refund) || (!(t.escrow.val == 10)))
-- G ([do Refund] → X ¬ [escrow=5])
def claim_1854bdaf8052ee (s : State) (a : Action) (t : State) : Bool :=
  (!(a == Refund) || (!(t.escrow.val == 5)))
-- G ([do Refund] → X [outcome=2])
def claim_9de0711ad19efd (s : State) (a : Action) (t : State) : Bool :=
  (!(a == Refund) || (t.outcome.val == 2))
-- G ([do SellerFunds] → X [seller=true])
def claim_76f3486899f2fd (s : State) (a : Action) (t : State) : Bool :=
  (!(a == SellerFunds) || (t.seller == true))

def holds (s : State) (a : Action) (t : State) : Bool :=
  claim_885e77639a6209 s a t &&
  claim_e8cdc1b1477d6b s a t &&
  claim_15da2e491b8126 s a t &&
  claim_bcf6486d21745f s a t &&
  claim_544e716887a293 s a t &&
  claim_44a0bf7484f588 s a t &&
  claim_90333c40939f6a s a t &&
  claim_7a6b4c9d5aa9d1 s a t &&
  claim_0396a979b39b32 s a t &&
  claim_066749d3bdf3af s a t &&
  claim_02c29c232078dc s a t &&
  claim_102cffa3553d3e s a t &&
  claim_bf26b7c8d37823 s a t &&
  claim_5ed5aa5a375349 s a t &&
  claim_a2894ed3d1bb2d s a t &&
  claim_4f3e2984a6de04 s a t &&
  claim_1854bdaf8052ee s a t &&
  claim_9de0711ad19efd s a t &&
  claim_76f3486899f2fd s a t
def checkEdge (s : State) (a : Action) : Bool :=
  match step true s a with
  | none => false
  | some none => true
  | some (some t) => decide (t ∈ region) && holds s a t
theorem closed : startState ∈ region ∧ ∀ s ∈ region, ∀ a ∈ actions, checkEdge s a = true := by
  decide +kernel
variable (r : Execution true)
theorem advance (i : Nat) (ih : r.s i ∈ region) :
    r.s (i+1) ∈ region ∧ holds (r.s i) (r.a i) (r.s (i+1)) = true := by
  have ha : r.a i ∈ actions := by cases r.a i <;> decide
  have h := closed.2 _ ih _ ha
  simpa [checkEdge, r.valid i, Bool.and_eq_true] using h
theorem reached (i : Nat) : r.s i ∈ region := by
  induction i with
  | zero => rw [r.start]; exact closed.1
  | succ i ih => exact (advance r i ih).1

theorem proof_claim_885e77639a6209 (i : Nat) :
    claim_885e77639a6209 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1
#print axioms proof_claim_885e77639a6209

theorem proof_claim_e8cdc1b1477d6b (i : Nat) :
    claim_e8cdc1b1477d6b (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_e8cdc1b1477d6b

theorem proof_claim_15da2e491b8126 (i : Nat) :
    claim_15da2e491b8126 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_15da2e491b8126

theorem proof_claim_bcf6486d21745f (i : Nat) :
    claim_bcf6486d21745f (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_bcf6486d21745f

theorem proof_claim_544e716887a293 (i : Nat) :
    claim_544e716887a293 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_544e716887a293

theorem proof_claim_44a0bf7484f588 (i : Nat) :
    claim_44a0bf7484f588 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_44a0bf7484f588

theorem proof_claim_90333c40939f6a (i : Nat) :
    claim_90333c40939f6a (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_90333c40939f6a

theorem proof_claim_7a6b4c9d5aa9d1 (i : Nat) :
    claim_7a6b4c9d5aa9d1 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_7a6b4c9d5aa9d1

theorem proof_claim_0396a979b39b32 (i : Nat) :
    claim_0396a979b39b32 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_0396a979b39b32

theorem proof_claim_066749d3bdf3af (i : Nat) :
    claim_066749d3bdf3af (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_066749d3bdf3af

theorem proof_claim_02c29c232078dc (i : Nat) :
    claim_02c29c232078dc (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.1.2
#print axioms proof_claim_02c29c232078dc

theorem proof_claim_102cffa3553d3e (i : Nat) :
    claim_102cffa3553d3e (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.1.2
#print axioms proof_claim_102cffa3553d3e

theorem proof_claim_bf26b7c8d37823 (i : Nat) :
    claim_bf26b7c8d37823 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.1.2
#print axioms proof_claim_bf26b7c8d37823

theorem proof_claim_5ed5aa5a375349 (i : Nat) :
    claim_5ed5aa5a375349 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.1.2
#print axioms proof_claim_5ed5aa5a375349

theorem proof_claim_a2894ed3d1bb2d (i : Nat) :
    claim_a2894ed3d1bb2d (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.1.2
#print axioms proof_claim_a2894ed3d1bb2d

theorem proof_claim_4f3e2984a6de04 (i : Nat) :
    claim_4f3e2984a6de04 (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.1.2
#print axioms proof_claim_4f3e2984a6de04

theorem proof_claim_1854bdaf8052ee (i : Nat) :
    claim_1854bdaf8052ee (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.1.2
#print axioms proof_claim_1854bdaf8052ee

theorem proof_claim_9de0711ad19efd (i : Nat) :
    claim_9de0711ad19efd (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.1.2
#print axioms proof_claim_9de0711ad19efd

theorem proof_claim_76f3486899f2fd (i : Nat) :
    claim_76f3486899f2fd (r.s i) (r.a i) (r.s (i+1)) = true := by
  have h := (advance r i (reached r i)).2
  simp only [holds, Bool.and_eq_true] at h
  exact h.2
#print axioms proof_claim_76f3486899f2fd

end Deadline