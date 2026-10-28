# Employee creation and reuse

Read [Staffing](staffing.md) before selecting roles. Use this workflow within verified approval for creation, reuse, initialization, and dispatch. Discover available tools and read their current schemas and authorization requirements before use.

## Initialize approved records

Read [Role knowledge](knowledge.md). Initialize `.agents/role/` records for manager and only the approved employees. Check destination directories, symlinks, and existing content; preserve existing work and investigate conflicts before writing.

Record the approved plan, authorization scope, confirmation source, and next actions in manager/STATUS.md. Disk records provide traceability; verify authorization from the actual user conversation. Ask only when required authorization cannot be established.

## Allocate conversation titles

Use the naming convention in [Bootstrap and recovery](bootstrap.md). Reserve 01 for the coordinator. Allocate other role conversations sequentially from 02, formatting numbers with at least two digits. Numbers above 99 retain all digits.

Before allocation, inspect INDEX assignments and accessible conversations belonging to the same verified project. Use project membership and verified conversation IDs to identify roles; titles and initials alone cannot establish identity. Different projects can share an initial.

Preserve a reused conversation's existing assignment. For an unassigned conversation, choose the next unused number above the highest registered or observed assignment, with 01 as the minimum baseline. Retain assignments available in surviving records and conversations, and allocate serially through the coordinator. Apply approved record removal through [Employee cleanup](cleanup.md). Before initialization approval, hold assignments in conversation context; persist them only after approval.

When duplicates exist, use registry records and conversation evidence to determine the established assignment. Keep that assignment and allocate a fresh number to the conflicting unassigned role within approved reuse scope. If ownership is ambiguous, ask the user before changing assignments or creating more roles. Multiple coordinator conversations claiming 01 require the user to identify the active coordinator before further dispatch.

## Create, reuse, and register

- Reuse: verify project membership, responsibilities, conversation ID, execution state, and conflicts with ongoing work. A title match alone is insufficient. Preserve the assigned number and apply the full standard title through set_thread_title using the verified threadId.
- Create: resolve projectId through list_projects and use create_thread only when explicitly authorized by the user or an approved plan. Supply the startup brief and approved task as the first prompt, and the full allocated title including project prefix, number, AI员工, and Chinese display name. Inherit user model settings.
- Register: record threadId only after successful creation. Treat clientThreadId or operation IDs as Creating until resolved. Record number, confirmed title, and conversation ID; emit any creation directive required by the tool.
- Verify uncertain creation outcomes through conversation and operation status before retrying. Report intended and actual titles separately when naming fails, preserving the assignment and marking naming pending.

The initial creation prompt dispatches the first task. For existing conversations and subsequent tasks, use [Role coordination](coordination.md). Follow asynchronous creation through the same coordination workflow.

## Startup and task brief

Fill in verified absolute project and role-directory paths before sending:

> Serve as [English role name] in [project root]. Read applicable project instructions, then ROLE.md, MEMORY.md, and STATUS.md in [project root]/.agents/role/[role-id]/. Use the primary Agency Agents identity and project adaptations recorded in ROLE.md. Task: [goal and concrete scope]. Inputs and evidence: [locations]. Dependencies and edit boundaries: [details]. Deliverables and acceptance criteria: [details]. Authorized scope: [details]. Reconcile records with current facts before working. At completion, blockage, or handoff, update your STATUS.md and record confirmed, reusable learning in MEMORY.md. Write generated role records and task briefs in English while preserving identifiers, source paths, and quoted evidence accurately. Report artifacts, verification evidence, pending checks, and next actions in your final response. Report required responsibility changes to the user before adopting them.

Send only context necessary for the task. Apply the dependency, shared-file ownership, and worktree integration rules in [Role coordination](coordination.md).
