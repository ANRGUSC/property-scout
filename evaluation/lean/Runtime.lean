-- The generated function uses only success, bind, byte literals, comparisons,
-- and checked byte addition and subtraction. None in Result means failure,
-- while some none represents a disabled action.
import Std
abbrev Result := Option
abbrev ok {α : Type} (x : α) : Result α := some x
structure Byte where
  val : Nat
  bound : val < 256
  deriving DecidableEq
instance : LT Byte := ⟨fun x y => x.val < y.val⟩
instance (x y : Byte) : Decidable (x < y) := inferInstanceAs (Decidable (x.val < y.val))
instance : HAdd Byte Byte (Result Byte) where
  hAdd x y := if h : x.val + y.val < 256 then some ⟨_, h⟩ else none
instance : HSub Byte Byte (Result Byte) where
  hSub x y := if y.val ≤ x.val then some ⟨x.val - y.val, by have := x.bound; omega⟩ else none
macro:max n:num noWs "#u8" : term => `(Byte.mk $n (by decide))
abbrev Std.U8 := Byte
