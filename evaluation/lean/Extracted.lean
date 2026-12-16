import Runtime
namespace kernel

/-- [kernel::State]
    Source: 'model-check/src/kernel.rs', lines 3:0-6:1
    Visibility: public -/
structure State where
  time : Std.U8
  buyer : Bool
  seller : Bool
  outcome : Std.U8
  escrow : Std.U8
  buyer_paid : Std.U8
  seller_paid : Std.U8

/-- [kernel::Action]
    Source: 'model-check/src/kernel.rs', lines 9:0-9:78
    Visibility: public -/
inductive Action where
| Idle : Action
| Tick : Action
| BuyerFunds : Action
| SellerFunds : Action
| BuyerApproves : Action
| Refund : Action

/-- [kernel::step]:
    Source: 'model-check/src/kernel.rs', lines 11:0-39:1
    Visibility: public -/
def step
  (deadline : Bool) (s : State) (a : Action) : Result (Option State) := do
  let «open» ←
    if s.outcome = 0#u8
    then if deadline
         then ok (decide (s.time < 2#u8))
         else ok true
    else ok false
  match a with
  | Action.Idle => ok (some s)
  | Action.Tick =>
    if s.time < 2#u8
    then let i ← s.time + 1#u8
         ok (some { s with time := i })
    else ok none
  | Action.BuyerFunds =>
    if «open»
    then
      if s.buyer
      then ok none
      else
        let i ← s.escrow + 5#u8
        ok (some { s with buyer := true, escrow := i })
    else ok none
  | Action.SellerFunds =>
    if «open»
    then
      if s.seller
      then ok none
      else
        let i ← s.escrow + 5#u8
        ok (some { s with seller := true, escrow := i })
    else ok none
  | Action.BuyerApproves =>
    if «open»
    then
      if s.buyer
      then
        if s.seller
        then
          let i ← 5#u8 - 2#u8
          let i1 ← 5#u8 + 2#u8
          ok (some
            {
              s
                with
                outcome := 1#u8,
                escrow := 0#u8,
                buyer_paid := i,
                seller_paid := i1
            })
        else ok none
      else ok none
    else ok none
  | Action.Refund =>
    if deadline
    then
      if s.time = 2#u8
      then
        if s.outcome = 0#u8
        then
          if s.buyer
          then
            let i ← if s.buyer
                      then ok 5#u8
                      else ok 0#u8
            if s.seller
            then
              ok (some
                {
                  s
                    with
                    outcome := 2#u8,
                    escrow := 0#u8,
                    buyer_paid := i,
                    seller_paid := 5#u8
                })
            else
              ok (some
                {
                  s
                    with
                    outcome := 2#u8,
                    escrow := 0#u8,
                    buyer_paid := i,
                    seller_paid := 0#u8
                })
          else
            if s.seller
            then
              let i ← if s.buyer
                        then ok 5#u8
                        else ok 0#u8
              if s.seller
              then
                ok (some
                  {
                    s
                      with
                      outcome := 2#u8,
                      escrow := 0#u8,
                      buyer_paid := i,
                      seller_paid := 5#u8
                  })
              else
                ok (some
                  {
                    s
                      with
                      outcome := 2#u8,
                      escrow := 0#u8,
                      buyer_paid := i,
                      seller_paid := 0#u8
                  })
            else ok none
        else ok none
      else ok none
    else ok none

end kernel
