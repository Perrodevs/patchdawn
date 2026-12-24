BEGIN TRANSACTION;
CREATE TABLE applying(
                chat INTEGER PRIMARY KEY, revision INTEGER NOT NULL,
                change_id INTEGER NOT NULL UNIQUE);
CREATE TABLE away_plans(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, goal INTEGER NOT NULL,
        state TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
        plan TEXT NOT NULL DEFAULT '', base TEXT NOT NULL DEFAULT '',
        steps TEXT NOT NULL DEFAULT '[]', seconds REAL NOT NULL DEFAULT 0,
        UNIQUE(project,goal));
CREATE TABLE batches(
                change_id INTEGER PRIMARY KEY, batch TEXT NOT NULL);
CREATE TABLE changes(id INTEGER PRIMARY KEY, project TEXT, chat INTEGER, name TEXT,
                  old TEXT, new TEXT, state TEXT, target INTEGER);
CREATE TABLE chat_titles(
                chat INTEGER PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL,
                lookup TEXT NOT NULL, UNIQUE(project,lookup));
CREATE TABLE chats(id INTEGER PRIMARY KEY, project TEXT, updated REAL, history TEXT, pending TEXT, revision INTEGER NOT NULL DEFAULT 0);
CREATE TABLE check_tools(
            project TEXT NOT NULL, tool TEXT NOT NULL, created REAL NOT NULL,
            command TEXT NOT NULL, identity TEXT NOT NULL,
            PRIMARY KEY(project, tool));
CREATE TABLE decision_aliases(
                project TEXT NOT NULL, alias TEXT NOT NULL, name TEXT NOT NULL,
                PRIMARY KEY(project,alias));
CREATE TABLE decision_history(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, id INTEGER NOT NULL UNIQUE,
            project TEXT NOT NULL, name TEXT NOT NULL, value_key TEXT NOT NULL,
            topic TEXT NOT NULL, choice TEXT NOT NULL, chat INTEGER, entry INTEGER,
            state TEXT NOT NULL CHECK(state IN ('superseded','retracted')),
            replaced_by INTEGER);
CREATE TABLE decision_mentions(
            id INTEGER PRIMARY KEY, project TEXT NOT NULL,
            last_chat INTEGER, last_entry INTEGER, last_seq INTEGER NOT NULL);
CREATE TABLE decision_opt_out(
                project TEXT PRIMARY KEY);
CREATE TABLE decision_scans(
                project TEXT NOT NULL, chat INTEGER NOT NULL, revision INTEGER NOT NULL,
                entries INTEGER NOT NULL, PRIMARY KEY(project,chat));
CREATE TABLE evaluations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL,
        version TEXT NOT NULL, suite TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, seconds REAL NOT NULL, calls INTEGER NOT NULL,
        tokens INTEGER, settings TEXT NOT NULL, results TEXT NOT NULL);
CREATE TABLE fleet_jobs(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, role TEXT NOT NULL,
        model TEXT NOT NULL, path TEXT NOT NULL, goal TEXT NOT NULL,
        digest TEXT NOT NULL, deps TEXT NOT NULL, state TEXT NOT NULL,
        reply TEXT NOT NULL DEFAULT '', proposed TEXT);
CREATE TABLE fleet_machines(
        project TEXT NOT NULL, machine TEXT NOT NULL, model TEXT NOT NULL,
        paths TEXT NOT NULL, PRIMARY KEY(project,machine));
CREATE TABLE fleet_sent(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, job INTEGER NOT NULL,
        machine TEXT NOT NULL, paths TEXT NOT NULL, bytes INTEGER NOT NULL,
        at REAL NOT NULL, outcome TEXT NOT NULL);
CREATE TABLE goal_context(
        goal INTEGER NOT NULL, position INTEGER NOT NULL, decisions TEXT NOT NULL,
        evidence INTEGER, PRIMARY KEY(goal,position));
CREATE TABLE goal_steps(
        goal INTEGER NOT NULL REFERENCES goals(id), position INTEGER NOT NULL,
        text TEXT NOT NULL, paths TEXT NOT NULL, deps TEXT NOT NULL,
        task INTEGER UNIQUE REFERENCES tasks(id), checked TEXT,
        PRIMARY KEY(goal,position));
CREATE TABLE goal_templates(
        name TEXT PRIMARY KEY, created REAL NOT NULL, steps TEXT NOT NULL);
CREATE TABLE goals(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, goal TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('draft','active','cancelled','done')),
        call_limit INTEGER NOT NULL DEFAULT 12, calls_used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE hooks(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, created REAL NOT NULL,
        request TEXT NOT NULL, identity TEXT NOT NULL, enabled INTEGER NOT NULL);
CREATE TABLE inference_nodes(
        name TEXT PRIMARY KEY COLLATE NOCASE NOT NULL, config TEXT NOT NULL);
CREATE TABLE learning(project TEXT PRIMARY KEY);
CREATE TABLE mcp_servers(
        project TEXT NOT NULL, name TEXT NOT NULL, created REAL NOT NULL,
        request TEXT NOT NULL, identity TEXT NOT NULL, PRIMARY KEY(project,name));
CREATE TABLE model_policy(project TEXT PRIMARY KEY,mode TEXT NOT NULL);
CREATE TABLE open_skills(
        scope TEXT NOT NULL, path TEXT NOT NULL, created REAL NOT NULL,
        digest TEXT NOT NULL, PRIMARY KEY(scope,path));
CREATE TABLE origins(
        change_id INTEGER PRIMARY KEY, at REAL NOT NULL, approval TEXT NOT NULL);
CREATE TABLE plugins(
                project TEXT NOT NULL, name TEXT NOT NULL, manifest TEXT NOT NULL,
                source TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0
                CHECK(enabled IN (0,1)), PRIMARY KEY(project,name));
CREATE TABLE project_decisions(
                id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
                name TEXT NOT NULL, value_key TEXT NOT NULL, topic TEXT NOT NULL,
                choice TEXT NOT NULL, chat INTEGER, entry INTEGER,
                UNIQUE(project,name,value_key));
CREATE TABLE project_rules(
        project TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL,
        content TEXT NOT NULL, declined TEXT NOT NULL, PRIMARY KEY(project,path));
CREATE TABLE rewind_intents(
        project TEXT PRIMARY KEY, edits TEXT NOT NULL, started INTEGER NOT NULL);
CREATE TABLE rewind_last(
        project TEXT PRIMARY KEY, source INTEGER NOT NULL, result INTEGER NOT NULL,
        revision INTEGER NOT NULL, watermark INTEGER NOT NULL,
        edits TEXT NOT NULL, tasks TEXT NOT NULL);
CREATE TABLE skills(
                name TEXT PRIMARY KEY, prompt TEXT NOT NULL,
                editable INTEGER NOT NULL CHECK(editable IN (0,1)));
CREATE TABLE tasks(
                id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat INTEGER,
                revision INTEGER NOT NULL, prompt TEXT NOT NULL, readonly INTEGER NOT NULL,
                state TEXT NOT NULL, step TEXT NOT NULL);
CREATE TABLE test_commands(
        project TEXT PRIMARY KEY, created REAL NOT NULL, request TEXT NOT NULL,
        command TEXT NOT NULL, identity TEXT NOT NULL,
        tests INTEGER, scripts TEXT);
CREATE TABLE test_containers(
        project TEXT PRIMARY KEY, created REAL NOT NULL, image TEXT NOT NULL,
        digest TEXT NOT NULL, command TEXT NOT NULL,
        tests INTEGER, scripts TEXT);
CREATE TABLE usage_log(
                chat INTEGER, received INTEGER, generated INTEGER, cached INTEGER,
                partial INTEGER);
CREATE TABLE workspace_edges(
      anchor TEXT NOT NULL, alias TEXT NOT NULL, dependency TEXT NOT NULL,
      PRIMARY KEY(anchor,alias,dependency));
CREATE TABLE workspace_members(
      anchor TEXT NOT NULL, alias TEXT NOT NULL, identity TEXT NOT NULL,
      access TEXT NOT NULL CHECK(access IN ('read','edit')),
      sharing INTEGER NOT NULL CHECK(sharing IN (0,1)), PRIMARY KEY(anchor,alias),
      UNIQUE(anchor, identity));
CREATE TABLE workspace_plans(
            id INTEGER PRIMARY KEY, owner TEXT NOT NULL, parts TEXT NOT NULL);
CREATE INDEX project_chats ON chats(project,updated);
CREATE INDEX project_changes ON changes(project,state);
CREATE INDEX project_tasks ON tasks(project,id);
CREATE UNIQUE INDEX active_goal
                  ON goals(project) WHERE state='active';
CREATE INDEX project_goals ON goals(project,id);
CREATE INDEX usage_by_chat ON usage_log(chat);
CREATE INDEX changes_by_chat ON changes(project,chat,state,id);
CREATE INDEX tasks_by_state ON tasks(project,state,id);
DELETE FROM "sqlite_sequence";
COMMIT;
