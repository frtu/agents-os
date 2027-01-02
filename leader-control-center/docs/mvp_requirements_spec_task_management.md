# Personal & Professional Task Management --- Product Requirements Specification

**Document type:** Product requirements specification
(solution-neutral)\
**Status:** Initial draft --- requirements captured, open for
validation\
**Version:** 0.1\
**Date:** 2027-01-02

------------------------------------------------------------------------

## 1. Purpose

Define the requirements for a task and work-management system that helps
an individual make steady, visible progress on personal and professional
topics.

The system must support work whose scope is initially unclear and
evolves over time. A user should be able to start with a small number of
tasks, make progress quickly, and progressively introduce more structure
only when it becomes useful.

The choice of implementation is intentionally open. This specification
does not prescribe a particular application, service, architecture,
database, or technology.

## 2. Product vision

The system should make it easy to:

1.  Capture a topic, request, objective, or area of responsibility.
2.  Break it down into manageable tasks at any useful level of detail.
3.  Start executing before the full scope is known.
4.  Record actual time spent, ideally per task and aggregated by topic.
5.  See meaningful incremental progress even when the final outcome is
    not yet defined.
6.  Review effort and outcomes to learn and improve future planning.
7.  Bring in other people when tasks need to be assigned or shared.
8.  Extend the system through integrations or an API when a clear need
    emerges.

**Core principle:** optimise for simplicity, low friction, quick
incremental wins, and visible return on invested time. Avoid requiring
users to design or maintain a complex project plan before they can
begin.

## 3. Users and usage context

### 3.1 Primary use

The primary use case is professional work management. The system must
also accommodate a smaller number of personal topics without making
personal task capture cumbersome.

### 3.2 Typical professional scenario

A user receives a broad request, for example, "Improve the data
platform."

At the beginning: - The scope and final deliverable may be uncertain. -
The user may only know a few initial actions. - The request may later
evolve into multiple workstreams. - New tasks and subtasks will be
discovered during execution. - Priorities and the plan may change as the
user learns.

The system must accommodate this evolution without forcing a rigid
project size or a fully specified plan at the outset.

### 3.3 Collaboration

Some tasks may need to be assigned to other people. The system should
support ownership, visibility of task status, and reminders to
responsible people, subject to permissions and notification settings.

## 4. Core concepts and information model

The names below describe conceptual entities, not a mandated database
schema.

### 4.1 Topic

A topic is the main container for a meaningful area of work. It may
represent a request, objective, project, initiative, or personal area.

A topic: - Can begin with an unclear or evolving scope. - Can contain
tasks directly. - May later be organised into workstreams, milestones,
or other groupings. - Should have a high-level progress view. - Should
aggregate relevant task activity and recorded time. - Does not need a
predefined final outcome to be useful.

### 4.2 Task

A task is an actionable unit of work associated with a topic.

Requirements: - Tasks can be created quickly with minimal mandatory
fields. - Tasks can be added, edited, reordered, reprioritised,
completed, reopened, or archived. - Tasks can be nested into subtasks,
with flexible granularity. - Users can start with a flat list and
introduce hierarchy later. - Tasks can have an owner or assignee where
collaboration is enabled. - Tasks can have a status, priority, due date,
reminder, and optional estimate. - Tasks should retain their association
with the parent topic when moved or reorganised.

### 4.3 Workstreams and milestones

A topic may evolve to contain multiple workstreams or milestones. This
structure is optional and should be introduced only when it helps.

The system should not require every topic to have workstreams or
milestones.

### 4.4 Work session / time entry

A work session records actual time spent working on a task or topic.

A useful record may include: - Associated task and topic. - Start and
end time, or recorded duration. - Date. - Optional note describing the
work performed. - Recording method (timer or manual entry), if
available.

The system should distinguish planned/estimated duration from actual
recorded time.

## 5. Functional requirements

Priority labels: - **P0 --- Essential:** required for a useful first
version. - **P1 --- Important:** expected for a mature everyday
workflow. - **P2 --- Later / optional:** valuable extension, not a
prerequisite for initial use.

### 5.1 Capture and start quickly

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  CAP-01                  P0                      Create a topic quickly
                                                  without completing a
                                                  lengthy setup form.

  CAP-02                  P0                      Add a first task
                                                  immediately, even when
                                                  the topic scope is
                                                  unknown.

  CAP-03                  P0                      Capture a task with a
                                                  title and minimal
                                                  required information.

  CAP-04                  P1                      Support a general inbox
                                                  or quick-capture
                                                  mechanism for unsorted
                                                  tasks.

  CAP-05                  P1                      Allow tasks to be
                                                  associated with an
                                                  existing topic after
                                                  capture.

  CAP-06                  P1                      Support quick capture
                                                  on mobile and desktop,
                                                  where available.
  -----------------------------------------------------------------------

### 5.2 Incremental task breakdown

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  BRK-01                  P0                      Add tasks to a topic at
                                                  any time, including
                                                  after work has started.

  BRK-02                  P0                      Add subtasks or nested
                                                  tasks without having to
                                                  define the full
                                                  hierarchy upfront.

  BRK-03                  P0                      Support both flat task
                                                  lists and progressively
                                                  deeper task structures.

  BRK-04                  P0                      Reorder, rename,
                                                  reprioritise, move,
                                                  complete, and reopen
                                                  tasks easily.

  BRK-05                  P1                      Allow a topic to grow
                                                  into multiple
                                                  workstreams or
                                                  milestones.

  BRK-06                  P1                      Allow tasks to be split
                                                  into smaller actions as
                                                  new information
                                                  emerges.

  BRK-07                  P1                      Preserve context and
                                                  parent-topic
                                                  association when tasks
                                                  are reorganised.

  BRK-08                  P2                      Support task
                                                  dependencies and
                                                  sequencing where
                                                  useful.
  -----------------------------------------------------------------------

### 5.3 Priority, status, and scheduling

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  PLN-01                  P0                      Set and change task
                                                  priority with minimal
                                                  friction.

  PLN-02                  P0                      Distinguish tasks that
                                                  are not started, in
                                                  progress, and
                                                  completed, or provide
                                                  an equally clear
                                                  workflow.

  PLN-03                  P0                      Support due dates and
                                                  reminders for tasks.

  PLN-04                  P1                      Support recurring tasks
                                                  where relevant.

  PLN-05                  P1                      Provide useful views
                                                  such as Today,
                                                  Upcoming, Overdue, and
                                                  High Priority.

  PLN-06                  P1                      Allow planning to
                                                  change as the user's
                                                  understanding of the
                                                  topic evolves.

  PLN-07                  P2                      Support calendar and
                                                  timeline planning.
  -----------------------------------------------------------------------

The exact number of priority levels and status names remains open.

### 5.4 Actual time tracking

Time tracking is a key requirement, not merely a nice-to-have.

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  TIM-01                  P0                      Record actual time
                                                  spent against a task or
                                                  topic.

  TIM-02                  P0                      Distinguish actual time
                                                  spent from estimated or
                                                  planned duration.

  TIM-03                  P1                      Support a timer or
                                                  stopwatch for recording
                                                  work sessions.

  TIM-04                  P1                      Support manual time
                                                  entry or correction for
                                                  work not captured live.

  TIM-05                  P1                      Retain a history of
                                                  sessions with date,
                                                  duration, and optional
                                                  notes.

  TIM-06                  P1                      Aggregate recorded time
                                                  from tasks to their
                                                  parent topic.

  TIM-07                  P1                      Make it possible to
                                                  inspect time spent on
                                                  individual tasks and
                                                  across a topic.

  TIM-08                  P2                      Compare estimated
                                                  effort with actual
                                                  effort.

  TIM-09                  P2                      Provide trends or
                                                  insights that help
                                                  improve future
                                                  estimates and work
                                                  habits.
  -----------------------------------------------------------------------

The system should avoid treating a planned duration or calendar block as
proof that work actually happened.

### 5.5 Progress and incremental wins

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  PRG-01                  P0                      Make completed tasks
                                                  and recent progress
                                                  visible.

  PRG-02                  P0                      Show progress at topic
                                                  level, not only
                                                  individual task level.

  PRG-03                  P0                      Provide a quick
                                                  overview that helps the
                                                  user understand a
                                                  topic's state.

  PRG-04                  P1                      Offer a visual task
                                                  workflow, such as a
                                                  board with To do,
                                                  Doing, and Done.

  PRG-05                  P1                      Offer a topic overview
                                                  with task status and
                                                  completion information.

  PRG-06                  P1                      Show actual time
                                                  invested at topic
                                                  level.

  PRG-07                  P1                      Surface recent
                                                  achievements or
                                                  completed tasks to
                                                  reinforce incremental
                                                  progress.

  PRG-08                  P2                      Provide a richer
                                                  dashboard combining
                                                  progress, time,
                                                  activity, and remaining
                                                  work.

  PRG-09                  P2                      Support learning from
                                                  historical patterns,
                                                  such as recurring
                                                  sources of delay or
                                                  estimation variance.
  -----------------------------------------------------------------------

Progress must remain useful when the final objective is not yet fully
defined. A simple completed-task count or activity history may be more
honest than a misleading percentage in such cases.

### 5.6 Assignment and collaboration

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  COL-01                  P1                      Assign a task to
                                                  another person where
                                                  collaboration is
                                                  supported.

  COL-02                  P1                      Make the responsible
                                                  person visible on the
                                                  task.

  COL-03                  P1                      Allow assignees to
                                                  receive task reminders
                                                  or notifications.

  COL-04                  P1                      Make task status and
                                                  completion visible to
                                                  relevant collaborators.

  COL-05                  P1                      Support shared topics
                                                  or projects with
                                                  appropriate access
                                                  controls.

  COL-06                  P2                      Support comments,
                                                  discussion, or updates
                                                  attached to a task.

  COL-07                  P2                      Support a useful
                                                  overview of tasks by
                                                  assignee.
  -----------------------------------------------------------------------

The required collaboration model, team size, and permission levels are
not yet specified.

### 5.7 Reminders and notifications

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  REM-01                  P0                      Provide reminders for
                                                  tasks with a relevant
                                                  date or time.

  REM-02                  P0                      Deliver notifications
                                                  through supported
                                                  devices or channels.

  REM-03                  P1                      Support recurring
                                                  reminders.

  REM-04                  P1                      Allow reminders to be
                                                  configured without
                                                  excessive steps.

  REM-05                  P1                      Notify assignees about
                                                  tasks assigned to them,
                                                  subject to their
                                                  settings.

  REM-06                  P2                      Support configurable
                                                  reminder policies or
                                                  escalation rules.
  -----------------------------------------------------------------------

Notification reliability, device support, and channel selection should
be evaluated during solution selection.

### 5.8 Extensibility, API, and automation

An API is desirable so that the system can be integrated with other
tools or used as a source of data for personal reporting and automation.

  -----------------------------------------------------------------------
  ID                      Priority                Requirement
  ----------------------- ----------------------- -----------------------
  EXT-01                  P1                      Provide a documented
                                                  and supported API, or a
                                                  credible supported
                                                  integration mechanism.

  EXT-02                  P1                      Allow authorised
                                                  external tools to read
                                                  topics/projects, tasks,
                                                  hierarchy, status,
                                                  priority, due dates,
                                                  and assignments.

  EXT-03                  P1                      Where supported, allow
                                                  authorised tools to
                                                  create and update tasks
                                                  and project structures.

  EXT-04                  P1                      Provide secure
                                                  authentication and
                                                  scoped permissions.

  EXT-05                  P1                      Document API limits,
                                                  supported fields, and
                                                  integration
                                                  constraints.

  EXT-06                  P2                      Support event
                                                  notifications,
                                                  webhooks, or equivalent
                                                  change events.

  EXT-07                  P2                      Support MCP or another
                                                  suitable interface for
                                                  AI assistants and
                                                  agent-based workflows.

  EXT-08                  P2                      Make it possible to
                                                  extract time entries
                                                  and progress
                                                  information for
                                                  external analysis.

  EXT-09                  P2                      Avoid dependence on
                                                  undocumented or fragile
                                                  private APIs for
                                                  critical workflows.
  -----------------------------------------------------------------------

API access should be assessed against the actual subscription tier. A
nominally available API is not sufficient if essential data or write
operations are restricted or prohibitively limited.

## 6. User experience and usability requirements

### 6.1 Simplicity first

-   A user should be able to create a topic and its first tasks without
    designing a project-management methodology.
-   Common actions should require few steps.
-   Optional fields should remain optional.
-   Advanced features should not overwhelm the default interface.
-   The user should be able to ignore advanced capabilities until they
    are needed.

### 6.2 Quick incremental wins

-   Completing a small task should produce a clear and immediate sense
    of progress.
-   The system should make it easy to identify a useful next action.
-   Progress should be visible without requiring extensive status
    maintenance.
-   Time recording should be sufficiently easy that it does not become a
    separate administrative burden.

### 6.3 Progressive adoption

The system should support an adoption path:

1.  Capture topics and simple tasks.
2.  Add priorities, due dates, and reminders.
3.  Introduce subtasks and workstreams when necessary.
4.  Track actual time.
5.  Review progress and effort.
6.  Add collaboration, reporting, and automation when justified.

The user must not need to configure all six stages at the beginning.

### 6.4 Cross-device use

Mobile and desktop access are desirable. The user should be able to
capture or update tasks conveniently from the devices they use. Exact
platform requirements and offline expectations remain to be confirmed.

## 7. Non-functional requirements

  -----------------------------------------------------------------------
  ID                                  Requirement
  ----------------------------------- -----------------------------------
  NFR-01                              The everyday experience must remain
                                      simple and responsive.

  NFR-02                              Core data must synchronise reliably
                                      across supported devices.

  NFR-03                              Data export or a credible way to
                                      retrieve user-owned data should be
                                      available.

  NFR-04                              API access must use secure
                                      authentication and appropriate
                                      permissions.

  NFR-05                              Personal and professional
                                      information must be protected by
                                      suitable privacy and security
                                      controls.

  NFR-06                              The solution should not require
                                      significant ongoing administration.

  NFR-07                              Core workflows should not depend on
                                      fragile unofficial integrations.

  NFR-08                              Subscription restrictions and usage
                                      limits must be transparent.
  -----------------------------------------------------------------------

Specific service-level, retention, hosting, compliance, and backup
requirements are not yet defined.

## 8. Proposed acceptance scenarios

These scenarios can be used to test candidate solutions. They are
behavioural tests, not a commitment to a particular implementation.

### Scenario 1 --- Start with an uncertain request

**Given** a new professional request whose full scope is unknown,\
**When** the user creates a topic and adds three initial tasks,\
**Then** the topic is usable immediately without requiring milestones, a
fixed hierarchy, or a complete plan.

### Scenario 2 --- Discover more work

**Given** an existing topic with tasks already in progress,\
**When** the user discovers additional work,\
**Then** they can add tasks and subtasks at the appropriate level
without rebuilding the topic.

### Scenario 3 --- Record effort over multiple sessions

**Given** a task worked on over several days,\
**When** the user records multiple work sessions,\
**Then** the system retains each session and shows the aggregate actual
time for the task and parent topic.

### Scenario 4 --- See progress before the final outcome is known

**Given** a topic whose final deliverable is not yet defined,\
**When** the user opens its overview,\
**Then** they can see completed, active, and remaining tasks, recent
wins, and time invested without relying solely on a potentially
misleading completion percentage.

### Scenario 5 --- Delegate and remind

**Given** a task that another person must complete,\
**When** the user assigns it and sets a relevant date or reminder,\
**Then** the responsible person can see the task and receive supported
notifications.

### Scenario 6 --- Extend through an API

**Given** an authorised external application or assistant,\
**When** it requests permitted task and topic data,\
**Then** it can retrieve the supported information securely and within
documented limits.

### Scenario 7 --- Grow without overengineering

**Given** a user who initially uses only simple lists,\
**When** they later need workstreams, richer progress reporting, or
integrations,\
**Then** they can adopt those capabilities without having to replace the
entire workflow unnecessarily.

## 9. Explicitly open decisions

These are intentionally unresolved and must not be silently converted
into assumptions.

1.  **Solution:** existing application, combination of applications, or
    custom system.
2.  **Hierarchy:** exact relationship between topics, projects,
    workstreams, milestones, tasks, and subtasks.
3.  **Progress model:** task completion, milestone completion,
    deliverables, qualitative status, or a combination.
4.  **Time tracking:** timer, manual entry, automatic tracking, or
    multiple methods.
5.  **Reporting:** required level of historical analysis and
    aggregation.
6.  **Collaboration:** occasional task delegation versus ongoing team
    project management.
7.  **Platforms:** exact mobile, desktop, and web requirements.
8.  **Integrations:** which external tools, agents, or services must
    connect.
9.  **Budget:** acceptable subscription cost, if any.
10. **Data governance:** hosting location, export, retention, backup,
    and privacy expectations.

## 10. Candidate evaluation framework

Candidate solutions should be tested against the same realistic workflow
rather than compared only by feature lists.

Suggested evaluation weights:

  Criterion                                          Weight
  ---------------------------------------------- ----------
  Simplicity and speed to first useful result           20%
  Incremental task breakdown and flexibility            20%
  Actual time tracking and aggregation                  20%
  Topic-level progress visibility and learning          15%
  Assignment and reminders                              10%
  API, integrations, and extensibility                  10%
  Cost and free-tier suitability                         5%
  **Total**                                        **100%**

These weights are provisional and can be adjusted. A candidate should
also be checked for hard blockers: a high overall score must not conceal
the absence of an essential capability.

### Suggested hands-on evaluation

Use one real, moderately sized professional topic and test each
candidate with the same actions:

1.  Create a topic and three initial tasks.
2.  Add a subtask after work has begun.
3.  Reorder and reprioritise tasks.
4.  Record at least two actual work sessions against a task.
5.  Inspect time aggregated at topic level.
6.  Review the topic's progress in a high-level view.
7.  Assign one task to another person and test its reminder.
8.  Retrieve the relevant data through a supported API or integration,
    if available.

Record: - Time to create the topic and first tasks. - Number of steps
required for common actions. - Friction when adding or restructuring
tasks. - Ease and accuracy of time recording. - Clarity of progress
reporting. - Notification behaviour. - Integration effort and
subscription restrictions.

The most suitable solution is the one that produces useful progress
quickly and remains viable as needs grow---not necessarily the one with
the longest feature list.

## 11. Initial delivery strategy

A staged approach is recommended, regardless of the eventual solution.

### Stage 1 --- Useful immediately

-   Topics and tasks.
-   Flexible subtasks.
-   Priority and status.
-   Due dates and reminders.
-   A simple topic overview.
-   Basic actual time recording, if available without substantial setup.

**Exit condition:** the user can manage one real topic and experience
visible incremental progress with little administration.

### Stage 2 --- Understand effort and progress

-   Reliable work-session history.
-   Time aggregation by task and topic.
-   Better progress overview.
-   Estimates versus actual effort.
-   Review of completed work and recent wins.

**Exit condition:** the user can explain where effort went and what
progress was achieved.

### Stage 3 --- Collaborate

-   Assignments.
-   Shared topics or projects.
-   Assignee notifications and reminders.
-   Task discussion or updates where needed.

**Exit condition:** delegated tasks can be followed up without
maintaining a separate manual tracking system.

### Stage 4 --- Extend

-   API and/or MCP integration.
-   External dashboards and analytics.
-   Automation and event-driven workflows.
-   More advanced project structures and reporting.

**Exit condition:** an extension solves a demonstrated problem and
provides enough value to justify its maintenance.

## 12. Decision principle

Do not select a solution because it appears most powerful.

Select the simplest solution that: - Supports immediate task capture and
incremental execution. - Makes actual effort and progress visible. -
Provides the required reminders and collaboration. - Has a credible path
to extensibility. - Does not impose unnecessary planning or maintenance
overhead.

The user should be able to obtain value on day one, learn from real
usage, and expand the system only when the return is clear.

------------------------------------------------------------------------

**End of specification --- version 0.1**
