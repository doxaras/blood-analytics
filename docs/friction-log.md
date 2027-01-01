# Blood friction log (0.0.28)

- The cache can't live inside the checkout, so the workspace is `db/` and the tools sit beside it.
- A function can't return a struct of views borrowed through another struct (`view_escapes`, even with
  `from { c }`). Passing each slice works.
- `std.os.Libc` (raw file writes) needs `ffi: Ffi {}` in `package.blood`.
- **Compiler bug:** calling `.len()` on a slice field as a function's result passes the type and ownership checks, then
  fails with `[lower] unsupported construct: invalid_bir (rule 33)`. Copying the field to a local first avoids it.
  Not reported upstream. Minimal case:
  ```
  pub struct T { index: view [u8] }
  pub fn n(t: T) -> u64 { t.index.len() }
  ```
- `std.sim.SimFs` lands all of a directory's name changes together, so it can't expose a missing directory sync between
  them. The `StrictNames` layer in `db_tests.blood` covers that.
- Good surprises: the disk simulator and crash sweep ship in the standard library, and the compiler caught a leaked lock
  on a test's error path.
- A package that others depend on can't also be a program, hence the separate `cli` package.
- A file mapping (`std.ReadMap`) can't be shared between threads without a mutex, so each running query borrows one of its own.
  They all show the same memory, so this costs little.
- Neither `Mutex` nor `Semaphore` is fair: under load some queries waited six seconds while others went ahead of them. There
  is no fair one in the standard library, so the server has its own, with numbered tickets (`db/server/gate.blood`).
- `with_timeout` runs its body as a task of its own, so it can't take a closure it knows nothing about, and a function can only ask whether
  it is cancelled from inside a `scope` of its own. A `Tasks` layer that answers "cancelled" after a deadline did the job in two lines,
  and lets a test cancel a query at any chosen block.
- A nice surprise: `Tasks` is an effect, so a layer of a few lines that changes `width()` makes running queries share the cores.
  The query code didn't change.
- The `http` library worked first time, including draining on SIGTERM and handing requests to worker threads.
- No wrong answers or memory errors so far.
