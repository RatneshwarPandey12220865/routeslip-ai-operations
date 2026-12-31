# Architecture

## A run, step by step

1. `POST /api/workflows/{id}/runs` validates the input, copies the workflow definition onto a new
   `runs` row, writes an audit entry and puts the run ID on the queue. The copy means that editing a
   workflow never changes a run in flight.
2. A worker claims the run with a conditional update (`queued` to `running`). If the queue delivers
   the job twice, the second claim matches no row and does nothing.
3. The definition is compiled to a LangGraph graph and invoked with the run ID as the thread ID.
   LangGraph saves a checkpoint after every node.
4. An approval node writes an `approvals` row and calls `interrupt`. The run becomes `waiting` and the
   worker is free.
5. A decision updates the approval and the run in one transaction and queues the run again. The graph
   resumes, reads the decision from the approval row and continues.

The decision is read from the database rather than passed through the queue. A stray or repeated
resume therefore cannot approve anything; the node finds the approval still pending and waits again.

## Doing each step once

LangGraph checkpoints after a node finishes, so there is a gap: a worker can commit a step's database
write and die before the checkpoint is saved. On restart LangGraph runs that node again.

Each successful step stores its output in `step_attempts` in **the same transaction** as its own
writes. Before doing any work, the executor looks for a successful attempt and returns the stored
output if there is one. `test_crash_between_commit_and_checkpoint_does_not_repeat_the_write` stops the
process in that gap and checks that the leave balance is reduced once.

SMTP cannot take part in a database transaction. The email is committed as `sending` before delivery.
If a worker dies during delivery, the next attempt finds that state and stops with an explanation,
because sending a customer the same email twice is worse than asking someone to check.

A worker that dies also leaves its run marked `running`. Every step renews a lease on the run, and a
scheduled task queues runs whose lease is more than ten minutes old.

## Failures

| Kind | Example | What happens |
| --- | --- | --- |
| Transient | rate limit, timeout, mail server refuses | Retried with exponential backoff, each attempt recorded |
| Permanent | vendor does not exist, budget used up | The run fails with a readable reason |
| Unexpected | a bug | The run fails, and the details go to the log only |

A failed run can be retried from the interface. It continues from the step that failed.

## Tenant isolation

Request handlers contain no tenant filters. `tenant_session(tenant_id)` binds the tenant to the
SQLAlchemy session, and two listeners do the rest:

- `do_orm_execute` adds `tenant_id = ?` to every SELECT, UPDATE and DELETE on a tenant-scoped model.
- `before_flush` stamps new rows and refuses to write a row that belongs to another tenant.

A session with neither a tenant nor the explicit `system` flag cannot run queries at all. A forgotten
filter is therefore an error in development and not a data leak.

The listeners cover ORM statements. Raw SQL is outside them, and the application uses none on tenant
data. PostgreSQL row-level security would be a sensible second layer.

## Workflow definitions are data

Tenants can edit definitions, so they are never evaluated as code. A value reference is a dotted path
such as `{{steps.read.fields.total}}`, and a condition is one of nine comparisons. References are
checked when a definition is saved: a step can only use inputs and earlier steps.

Money decisions are made by `check` steps, which are plain comparisons. The model reads the invoice;
it does not decide whether the total matches the purchase order.

## Untrusted documents

An invoice can contain text addressed to the model. Three things limit the harm: document text is
delimited and labelled as data, the model has no tools and can only return the requested fields, and
anything it produces passes a person before it leaves the system.

## Roles

| | Viewer | Operator | Approver | Admin |
| --- | --- | --- | --- | --- |
| See runs, approvals, costs, audit log | yes | yes | yes | yes |
| Start, cancel and retry runs | | yes | yes | yes |
| Decide on approvals | | | yes | yes |
| Edit workflows, manage people, run evals | | | | yes |

Nobody can approve a run they started, admins included, unless the approval step allows it.
