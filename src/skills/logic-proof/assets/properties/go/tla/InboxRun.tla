------------------------------ MODULE InboxRun ------------------------------
(* Is a recorded run of the real consumer a behaviour of the model? The gate *)
(* reads the two messages of Judge: keep their words.                        *)
EXTENDS InboxRules, TLC, TLCExt, Json, IOUtils

Run == ndJsonDeserialize(IOEnv.RUN)
VARIABLE line
E == Run[line]
Is(name) == line <= Len(Run) /\ E.event = name

Logged ==
  \/ Is("read") /\ Read(E.consumer) /\ offset'[E.consumer] = E.offset
  \/ Is("save") /\ Id(E.consumer) = E.id /\ Save(E.consumer) /\ E.new = (applied' # applied)
  \/ Is("commit") /\ offset[E.consumer] = E.offset /\ E.ok = (owner = E.consumer) /\ Commit(E.consumer)
  \/ Is("assign") /\ Move(E.consumer)
  \/ Is("crash") /\ (Crash(E.consumer) \/ (at[E.consumer] = "idle" /\ UNCHANGED vars))

RunSpec == Init /\ line = 1 /\ [][Logged /\ line' = line + 1]_<<vars, line>>

Judge ==
  LET taken == TLCGet("stats").diameter - 1 IN
  IF taken = Len(Run) THEN PrintT("RUN ACCEPTED, events " \o ToString(taken))
  ELSE PrintT("RUN REFUSED at event " \o ToString(taken + 1) \o ": " \o ToString(Run[taken + 1]))
=============================================================================
