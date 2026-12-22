import Payout.Model
import Lean.Data.Json
/-! Answers shared cases with the model, in the same form as `logic/payout_adapter.py`: one JSON object per line. -/
open Lean Payout

def request (line : String) : Except String Request := do
  let j ← Json.parse line
  let field (name : String) : Except String Int := do (← j.getObjVal? name).getInt?
  return { asked := ← field "asked", balance := ← field "balance", limit := ← field "limit", lot := ← field "lot" }

def Outcome.text : Outcome → String
  | .paid => "paid"
  | .cut => "cut"
  | .refused => "refused"

partial def answer (input output : IO.FS.Stream) : IO Unit := do
  let line ← input.getLine
  if line.isEmpty then return
  match request line with
  | .error problem => throw (IO.userError s!"{problem} in {line}")
  | .ok r =>
    let a := payout r
    output.putStrLn (Json.mkObj [("outcome", .str (Outcome.text a.outcome)), ("amount", toJson a.amount)]).compress
  answer input output

def main : IO Unit := do answer (← IO.getStdin) (← IO.getStdout)
