/* eslint-disable */
// shortcut: what the backend stopped serving in 0.2.1 (recipes, teams and team leads, the chat's
// team rows, the shared folder, a note's team), typed here as it was served - the removed fields
// optional - so the page's parts that still read them compile until the frontend half of 0.2.1
// removes them; then this file and its uses in types.ts go.
import type { components } from './generated'

type Old = {
  CandidateModel: {
    model_id?: string | null
    provider_id: string
  }
  CandidatesPick: {
    agent: string
    by: 'user' | 'orchestrator' | 'koloni' | 'judge'
    goes_on: string
    said: string
  }
  ChatTeamIn: {
    no_recipe: boolean
    recipe_id?: string | null
    team_id: string
  }
  ChatTeamOut: {
    no_recipe: boolean
    picked_by: 'lead' | 'user'
    recipe_id: string | null
    state?: Old['ChatTeamState'] | null
    team_id: string
    why: string | null
  }
  ChatTeamState: {
    agents: string[]
    ended_ready?: boolean | null
    judge_rounds?: Old['JudgeRound'][]
    passes: Old['RecipePass'][]
    pick_rounds?: Old['CandidatesPick'][]
    recipe: string
    run_id: string
    status: 'running' | 'ready' | 'done' | 'in' | 'failed' | 'stopped' | 'interrupted' | 'waiting'
    steps: Old['RecipePart'][]
    team: string
    why?: string | null
  }
  JudgeRound: {
    asked: boolean
    kept?: string | null
    line?: string | null
    model?: string | null
    names: {
      [key: string]: string
    }
    read: string[]
    readings: {
      [key: string]: number
    }[]
  }
  Placed: {
    stage_id: string
  }
  ReadyAdded: {
    added: string[]
    skipped: {
      [key: string]: string
    }
  }
  ReadyIn: {
    names?: string[] | null
  }
  RecipeAgents: {
    least: number
    most: number
  }
  RecipeArrow: {
    from: string
    to: string
  }
  RecipeBranchStep: {
    name: string
    state: 'done' | 'now' | 'next' | 'stopped'
  }
  RecipeChecks: {
    config: boolean
    docs: boolean
    fix_rounds?: number | 'until' | null
    review: boolean
    scripts: boolean
    style: boolean
    tests: boolean
    ui: boolean
  }
  RecipeDraftIn: {
    conversation_id?: string | null
    text: string
  }
  RecipeDraftOut: {
    graph: Old['RecipeGraph']
    model_id: string | null
    name: string
    provider_name: string
  }
  RecipeEnd: {
    id: string
    pos?: Old['RecipePos'] | null
  }
  RecipeGraph: {
    arrows: Old['RecipeArrow'][]
    checks?: Old['RecipeChecks'] | null
    ends: Old['RecipeEnd'][]
    groups: Old['RecipeGroup'][]
    loops: Old['RecipeLoop'][]
    steps: Old['RecipeStep'][]
    version: 1
  }
  RecipeGroup: {
    id: string
    name: string
    pos?: Old['RecipePos'] | null
    wait: 'all' | 'first'
  }
  RecipeIn: {
    graph: Old['RecipeGraph']
    name: string
  }
  RecipeLoop: {
    from: string
    rounds?: number | null
    to: string
  }
  RecipeOut: {
    agents?: Old['RecipeAgents'] | null
    file?: string | null
    graph: Old['RecipeGraph']
    id: string
    name: string
    project_id?: string | null
    ready: boolean
  }
  RecipePart: {
    asks: boolean
    best?: number | null
    best_said?: string | null
    branches?: Old['RecipeBranchStep'][][] | null
    draws?: {
      [key: string]: number
    } | null
    group: boolean
    id: string
    left_out: string[]
    missed?: number | null
    name: string
    own_check: boolean
    round: number
    rounds?: number | null
    scores?: string | null
    state: 'done' | 'now' | 'next' | 'skipped'
    unmet?: string | null
  }
  RecipePass: {
    agents: string[]
    part: string
  }
  RecipePos: {
    x: number
    y: number
  }
  RecipeStep: {
    ask_me: boolean
    done_when: 'done' | 'no_findings'
    group?: string | null
    id: string
    if_fails: 'ask' | 'stop'
    name: string
    pos?: Old['RecipePos'] | null
    when?: 'problem' | null
    who: Old['WhoRole'] | Old['WhoTeam'] | Old['WhoLead'] | Old['WhoExperts'] | Old['WhoCandidates']
  }
  RecipeWriter: {
    asks?: string | null
    why: string | null
  }
  RecipesOut: {
    broken: string[]
    ready_gone: Old['RecipeOut'][]
    recipes: Old['RecipeOut'][]
    writer: Old['RecipeWriter']
  }
  SharedFileOut: {
    at: string
    path: string
  }
  StageIn: {
    name: string
  }
  StageOrder: {
    order: string[]
  }
  StageOut: {
    id: string
    name: string
    roles: string[]
    together: boolean
  }
  StagePatch: {
    name?: string | null
    together?: boolean | null
  }
  TeamIn: {
    name: string
  }
  TeamOut: {
    default_recipe_id: string | null
    id: string
    lead: components['schemas']['RoleOut']
    lead_may_pick: boolean
    lead_on: boolean
    name: string
    roles: string[]
    stages: Old['StageOut'][]
  }
  TeamPatch: {
    default_recipe_id?: string | null
    lead_may_pick?: boolean | null
    lead_on?: boolean | null
    name?: string | null
  }
  WhoCandidates: {
    candidates: string
    models: ('auto' | 'same') | Old['CandidateModel'][]
    most: number
    target?: number | null
  }
  WhoExperts: {
    experts: 'all' | 'stale' | 'learned'
  }
  WhoLead: {
    lead: true
  }
  WhoRole: {
    most?: number | null
    role: string
  }
  WhoTeam: {
    team: string
  }
  // (the old shapes of the schemas that lost fields, for their gone fields alone)
  WasBoardPostOut: {
    agent_id: string | null
    content: string
    created_at: string
    everyone: boolean
    id: string
    koloni: boolean
    read_by: string[]
    run_id: string
    seq: number
    team: string | null
    team_id: string | null
  }
  WasConversationListed: {
    also_in: string[]
    archived_at: string | null
    backlog_task: components['schemas']['ListedBacklogTask'] | null
    created_at: string
    id: string
    kept: boolean
    lead_effort: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    model_id: string | null
    page_scripts: boolean
    part: string | null
    permission_mode: 'full_auto'
    plan_first: boolean
    project_id: string | null
    provider_id: string | null
    read_in: string[]
    reports: number
    teams: Old['ChatTeamOut'][]
    teams_mode: 'lead' | 'manual' | 'none'
    title: string
    updated_at: string
    wrote: boolean
  }
  WasConversationOut: {
    also_in: string[]
    archived_at: string | null
    created_at: string
    id: string
    lead_effort: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    model_id: string | null
    page_scripts: boolean
    part: string | null
    permission_mode: 'full_auto'
    plan_first: boolean
    project_id: string | null
    provider_id: string | null
    read_in: string[]
    teams: Old['ChatTeamOut'][]
    teams_mode: 'lead' | 'manual' | 'none'
    title: string
    updated_at: string
  }
  WasConversationPatch: {
    also_in?: string[] | null
    archived?: boolean | null
    lead_effort?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    model_id?: string | null
    page_scripts?: boolean | null
    part?: string | null
    permission_mode?: 'full_auto' | null
    plan_first?: boolean | null
    project_id?: string | null
    provider_id?: string | null
    read_in?: string[] | null
    teams?: Old['ChatTeamIn'][] | null
    teams_mode?: ('lead' | 'manual' | 'none') | null
    title?: string | null
  }
  WasHistoryJob: {
    conversation_id: string
    conversation_title: string
    created_at: string
    id: string
    model_id: string | null
    provider_name: string | null
    recipes: string[]
    role_name: string
    status:
      | 'proposed'
      | 'queued'
      | 'running'
      | 'waiting'
      | 'blocked'
      | 'completed'
      | 'failed'
      | 'cancelled'
      | 'rejected'
      | 'interrupted'
    teams: string[]
  }
  WasProjectOut: {
    also_in: string[]
    created_at: string
    git_start?: string | null
    readonly held_env: string[]
    id: string
    readonly koloni: components['schemas']['KoloniOut']
    measure_command: string | null
    memory_links: string[]
    name: string
    pass_env: string | null
    read_in: string[]
    root_path: string
    teams: Old['ChatTeamIn'][]
    teams_mode: 'lead' | 'manual' | 'none'
    test_commands: {
      [key: string]: string
    }
  }
  WasProjectPatch: {
    also_in?: string[] | null
    measure_command?: string | null
    memory_links?: string[] | null
    pass_env?: string | null
    read_in?: string[] | null
    teams?: Old['ChatTeamIn'][] | null
    teams_mode?: ('lead' | 'manual' | 'none') | null
  }
  WasRoleIn: {
    context_window?: number | null
    description: string
    effort?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    enabled: boolean
    inside_cli: boolean
    instructions: string
    kind?: string | null
    max_effort?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    max_tokens?: number | null
    model_id?: string | null
    models?: components['schemas']['PreferredModel'][] | null
    name: string
    pick_from?: string[] | null
    provider_id?: string | null
    teams?: string[]
    tier?: ('fast' | 'balanced' | 'strongest' | 'conversation') | null
    tier_max?: ('fast' | 'balanced' | 'strongest') | null
    tier_min?: ('fast' | 'balanced' | 'strongest') | null
    tools: string[]
  }
  WasRoleModelOut: {
    cannot_pick: {
      [key: string]: string
    }
    cannot_run: string | null
    cannot_step?: string | null
    context_window?: number | null
    efforts?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max')[] | null
    follows_chat: boolean
    level_named: boolean
    model_id: string | null
    moved?: string | null
    pick_from: string[]
    provider_name: string
    role: string
    run_on: components['schemas']['RunOn'][]
    source: 'role' | 'tier' | 'conversation' | 'default'
    tier: ('fast' | 'balanced' | 'strongest') | null
  }
  WasRoleOut: {
    builtin: boolean
    context_window: number | null
    created_at: string
    created_by_agent: boolean
    description: string
    effort: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    enabled: boolean
    id: string
    inside_cli: boolean
    instructions: string
    kind: string
    knows: components['schemas']['KnowsOut'][]
    max_effort: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    max_tokens: number | null
    mcp: string[]
    model_id: string | null
    models: components['schemas']['PreferredModel'][] | null
    name: string
    pick_from: string[] | null
    provider_id: string | null
    skills: string[]
    teams: string[]
    tier: ('fast' | 'balanced' | 'strongest' | 'conversation') | null
    tier_max: ('fast' | 'balanced' | 'strongest') | null
    tier_min: ('fast' | 'balanced' | 'strongest') | null
    tools: string[]
    updated_at: string
  }
  WasRolePatch: {
    context_window?: number | null
    description?: string | null
    effort?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    enabled?: boolean | null
    inside_cli?: boolean | null
    instructions?: string | null
    kind?: string | null
    max_effort?: ('off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max') | null
    max_tokens?: number | null
    mcp?: string[] | null
    model_id?: string | null
    models?: components['schemas']['PreferredModel'][] | null
    name?: string | null
    pick_from?: string[] | null
    provider_id?: string | null
    skills?: string[] | null
    teams?: string[] | null
    tier?: ('fast' | 'balanced' | 'strongest' | 'conversation') | null
    tier_max?: ('fast' | 'balanced' | 'strongest') | null
    tier_min?: ('fast' | 'balanced' | 'strongest') | null
    tools?: string[] | null
  }
  WasRolesHistoryOut: {
    days: number
    jobs: components['schemas']['HistoryJob'][]
    jobs_limit: number
    lead_turns: number
    recipes: components['schemas']['HistoryCount'][]
    roles: components['schemas']['HistoryCount'][]
    teams: components['schemas']['HistoryCount'][]
  }
  WasRunOn: {
    model_id: string | null
    provider_id: string
    step: boolean
  }
  WasRunOut: {
    by_user: boolean
    compare_id: string | null
    conversation_id: string
    created_at: string
    ended_at: string | null
    error: string | null
    id: string
    input_tokens: number | null
    model_id: string | null
    output_tokens: number | null
    plan: components['schemas']['PlanOut'] | null
    plan_turn: boolean
    started_at: string | null
    status: 'queued' | 'running' | 'waiting_approval' | 'completed' | 'failed' | 'cancelled' | 'interrupted'
    task_id?: string | null
    teams?: Old['ChatTeamOut'][] | null
    topic_id: string | null
    trigger_id: string | null
    trigger_name: string | null
    unattended: boolean
    woken: boolean
  }
}

/** Each schema the API no longer has, as it was. */
export type GoneSchemas = {
  [
    K in
      | 'CandidateModel'
      | 'CandidatesPick'
      | 'ChatTeamIn'
      | 'ChatTeamOut'
      | 'ChatTeamState'
      | 'JudgeRound'
      | 'Placed'
      | 'ReadyAdded'
      | 'ReadyIn'
      | 'RecipeAgents'
      | 'RecipeArrow'
      | 'RecipeBranchStep'
      | 'RecipeChecks'
      | 'RecipeDraftIn'
      | 'RecipeDraftOut'
      | 'RecipeEnd'
      | 'RecipeGraph'
      | 'RecipeGroup'
      | 'RecipeIn'
      | 'RecipeLoop'
      | 'RecipeOut'
      | 'RecipePart'
      | 'RecipePass'
      | 'RecipePos'
      | 'RecipeStep'
      | 'RecipeWriter'
      | 'RecipesOut'
      | 'SharedFileOut'
      | 'StageIn'
      | 'StageOrder'
      | 'StageOut'
      | 'StagePatch'
      | 'TeamIn'
      | 'TeamOut'
      | 'TeamPatch'
      | 'WhoCandidates'
      | 'WhoExperts'
      | 'WhoLead'
      | 'WhoRole'
      | 'WhoTeam'
  ]: Old[K]
}

export type GoneBoardPostOut = Partial<Pick<Old['WasBoardPostOut'], 'everyone' | 'team' | 'team_id'>>
export type GoneConversationListed = Partial<Pick<Old['WasConversationListed'], 'teams' | 'teams_mode'>>
export type GoneConversationOut = Partial<Pick<Old['WasConversationOut'], 'teams' | 'teams_mode'>>
export type GoneConversationPatch = Partial<Pick<Old['WasConversationPatch'], 'teams' | 'teams_mode'>>
export type GoneHistoryJob = Partial<Pick<Old['WasHistoryJob'], 'recipes' | 'teams'>>
export type GoneProjectOut = Partial<Pick<Old['WasProjectOut'], 'teams' | 'teams_mode'>>
export type GoneProjectPatch = Partial<Pick<Old['WasProjectPatch'], 'teams' | 'teams_mode'>>
export type GoneRoleIn = Partial<Pick<Old['WasRoleIn'], 'teams'>>
export type GoneRoleModelOut = Partial<Pick<Old['WasRoleModelOut'], 'cannot_step'>>
export type GoneRoleOut = Partial<Pick<Old['WasRoleOut'], 'teams'>>
export type GoneRolePatch = Partial<Pick<Old['WasRolePatch'], 'teams'>>
export type GoneRolesHistoryOut = Partial<Pick<Old['WasRolesHistoryOut'], 'recipes' | 'teams'>>
export type GoneRunOn = Partial<Pick<Old['WasRunOn'], 'step'>>
export type GoneRunOut = Partial<Pick<Old['WasRunOut'], 'teams'>>
