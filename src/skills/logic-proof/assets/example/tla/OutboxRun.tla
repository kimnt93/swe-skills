----------------------------- MODULE OutboxRun -----------------------------
(* Is a recorded run of the real worker a behaviour of the model? Every line *)
(* of the file named by RUN must be one action with the recorded values. The *)
(* gate reads the two messages of Judge: keep their words.                   *)
EXTENDS OutboxRules, Sequences, TLC, TLCExt, Json, IOUtils

Run == ndJsonDeserialize(IOEnv.RUN)
VARIABLE line
E == Run[line]
Is(name) == line <= Len(Run) /\ E.event = name

Logged ==
  \/ Is("claim") /\ Claim(E.worker, E.job) /\ token'[E.job] = E.token
  \/ Is("send") /\ lease[E.worker].job = E.job /\ Send(E.worker) /\ E.new = (delivered' # delivered)
  \/ Is("finish") /\ lease[E.worker] = [job |-> E.job, token |-> E.token]
                  /\ E.ok = MayFinish(E.worker) /\ Finish(E.worker)
  \/ Is("expire") /\ (RunsOut(E.job) \/ Late(E.job))
  \/ Is("crash") /\ (Crash(E.worker) \/ (at[E.worker] = "idle" /\ UNCHANGED vars))

RunSpec == Init /\ line = 1 /\ [][Logged /\ line' = line + 1]_<<vars, line>>

Judge ==
  LET taken == TLCGet("stats").diameter - 1 IN
  IF taken = Len(Run) THEN PrintT("RUN ACCEPTED, events " \o ToString(taken))
  ELSE PrintT("RUN REFUSED at event " \o ToString(taken + 1) \o ": " \o ToString(Run[taken + 1]))
=============================================================================
