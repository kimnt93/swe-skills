------------------------------- MODULE Outbox -------------------------------
(* The model of shop/outbox.py: workers with a lease send each saved job.     *)
(* One action is one call the worker makes, so a worker can die between any   *)
(* two of them. Time is not counted: a lease may run out at any moment.       *)
EXTENDS Naturals

CONSTANTS
  Workers, Jobs,
  MaxCrash,     \* how often a worker may die
  MaxSlow,      \* how often a lease may run out while its worker still works
  (* The protections. TRUE is the code; the gate switches each one off to see that a rule needs it. *)
  Retake,       \* Store.claim: a job whose lease ran out can be claimed again
  Key,          \* work_once: the key is the job's id, so the gateway drops a repeat
  SendFirst,    \* work_once: send, then finish
  Fence         \* Store.finish: only the latest token may finish

VARIABLES
  done,         \* job -> marked done
  token,        \* job -> the token of its latest lease
  held,         \* job -> its latest lease has not run out
  delivered,    \* job -> messages the customer got
  at,           \* worker -> idle, claimed, sent (or finished, when SendFirst is off)
  lease,        \* worker -> the job and the token it works with
  crashes, slows

vars == <<done, token, held, delivered, at, lease, crashes, slows>>
None == [job |-> 0, token |-> 0]

Init ==
  /\ done = [j \in Jobs |-> FALSE]
  /\ token = [j \in Jobs |-> 0]
  /\ held = [j \in Jobs |-> FALSE]
  /\ delivered = [j \in Jobs |-> 0]
  /\ at = [w \in Workers |-> "idle"]
  /\ lease = [w \in Workers |-> None]
  /\ crashes = 0
  /\ slows = 0

(* shop/outbox.py:Store.claim *)
Claim(w, j) ==
  /\ at[w] = "idle" /\ ~done[j] /\ ~held[j]
  /\ token' = [token EXCEPT ![j] = @ + 1]
  /\ held' = [held EXCEPT ![j] = TRUE]
  /\ lease' = [lease EXCEPT ![w] = [job |-> j, token |-> token[j] + 1]]
  /\ at' = [at EXCEPT ![w] = "claimed"]
  /\ UNCHANGED <<done, delivered, crashes, slows>>

MoveOn(w, next) ==
  /\ at' = [at EXCEPT ![w] = next]
  /\ lease' = IF next = "idle" THEN [lease EXCEPT ![w] = None] ELSE lease

(* shop/outbox.py:work_once, the call of Gateway.send *)
Send(w) ==
  /\ at[w] = IF SendFirst THEN "claimed" ELSE "finished"
  /\ LET j == lease[w].job IN
       delivered' = IF Key /\ delivered[j] > 0 THEN delivered ELSE [delivered EXCEPT ![j] = @ + 1]
  /\ MoveOn(w, IF SendFirst THEN "sent" ELSE "idle")
  /\ UNCHANGED <<done, token, held, crashes, slows>>

MayFinish(w) == Fence => lease[w].token = token[lease[w].job]

(* shop/outbox.py:Store.finish *)
Finish(w) ==
  /\ at[w] = IF SendFirst THEN "sent" ELSE "claimed"
  /\ done' = IF MayFinish(w) THEN [done EXCEPT ![lease[w].job] = TRUE] ELSE done
  /\ MoveOn(w, IF SendFirst THEN "idle" ELSE "finished")
  /\ UNCHANGED <<token, held, delivered, crashes, slows>>

Working(j) == \E w \in Workers : lease[w] = [job |-> j, token |-> token[j]]

(* The lease of a worker that is gone runs out: sooner or later it does. *)
RunsOut(j) ==
  /\ Retake /\ held[j] /\ ~done[j] /\ ~Working(j)
  /\ held' = [held EXCEPT ![j] = FALSE]
  /\ UNCHANGED <<done, token, delivered, at, lease, crashes, slows>>

(* The lease of a worker that is only slow runs out: it may happen. *)
Late(j) ==
  /\ Retake /\ held[j] /\ ~done[j] /\ Working(j) /\ slows < MaxSlow
  /\ held' = [held EXCEPT ![j] = FALSE]
  /\ slows' = slows + 1
  /\ UNCHANGED <<done, token, delivered, at, lease, crashes>>

Crash(w) ==
  /\ at[w] # "idle" /\ crashes < MaxCrash
  /\ crashes' = crashes + 1
  /\ MoveOn(w, "idle")
  /\ UNCHANGED <<done, token, held, delivered, slows>>

Next ==
  \/ \E w \in Workers, j \in Jobs : Claim(w, j)
  \/ \E w \in Workers : Send(w)
  \/ \E w \in Workers : Finish(w)
  \/ \E j \in Jobs : RunsOut(j)
  \/ \E j \in Jobs : Late(j)
  \/ \E w \in Workers : Crash(w)

(* What must happen sooner or later; a crash and a slow worker need not. *)
Fair ==
  /\ \A j \in Jobs : WF_vars(\E w \in Workers : Claim(w, j)) /\ WF_vars(RunsOut(j))
  /\ \A w \in Workers : WF_vars(Send(w)) /\ WF_vars(Finish(w))

Spec == Init /\ [][Next]_vars /\ Fair
=============================================================================
