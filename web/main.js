const API_BASE = "/api/v1";

const TOKEN_KEY = "ph_demo_token";
const WORKSPACE_KEY = "ph_demo_workspace_id";

let token = localStorage.getItem(TOKEN_KEY) || "";
let workspaceId = localStorage.getItem(WORKSPACE_KEY) || "";

const registerForm = document.getElementById("register-form");
const loginForm = document.getElementById("login-form");
const createTaskForm = document.getElementById("create-task-form");
const loadTasksBtn = document.getElementById("load-tasks-btn");
const clearSessionBtn = document.getElementById("clear-session-btn");
const tasksList = document.getElementById("tasks-list");
const statusLine = document.getElementById("status-line");
const tokenState = document.getElementById("token-state");
const workspaceState = document.getElementById("workspace-state");

function setStatus(text, isError = false) {
  statusLine.textContent = text;
  statusLine.classList.toggle("error", isError);
}

function refreshSessionView() {
  tokenState.textContent = token ? "saved" : "-";
  workspaceState.textContent = workspaceId || "-";
}

function saveSession(nextToken, nextWorkspaceId) {
  token = nextToken || "";
  workspaceId = nextWorkspaceId || "";

  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }

  if (workspaceId) {
    localStorage.setItem(WORKSPACE_KEY, workspaceId);
  } else {
    localStorage.removeItem(WORKSPACE_KEY);
  }

  refreshSessionView();
}

function authHeaders() {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function workspaceHeaders() {
  return {
    ...authHeaders(),
    ...(workspaceId ? { "X-Workspace-Id": workspaceId } : {}),
  };
}

function getErrorMessage(payload, status) {
  if (payload && typeof payload === "object") {
    if (typeof payload.message === "string" && payload.message) {
      return payload.message;
    }
    if (typeof payload.detail === "string" && payload.detail) {
      return payload.detail;
    }
  }
  return `Request failed (${status})`;
}

async function api(path, options = {}) {
  const { body, headers = {}, withAuth = false, withWorkspace = false, method = "GET" } = options;

  if ((withAuth || withWorkspace) && !token) {
    throw new Error("Please login first");
  }
  if (withWorkspace && !workspaceId) {
    throw new Error("Workspace is not selected");
  }

  const mergedHeaders = {
    ...headers,
    ...(withWorkspace ? workspaceHeaders() : withAuth ? authHeaders() : {}),
  };

  if (body !== undefined) {
    mergedHeaders["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: mergedHeaders,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    throw new Error(getErrorMessage(payload, response.status));
  }

  return payload;
}

async function loadFirstWorkspace() {
  const items = await api("/auth/workspaces", { withAuth: true });
  if (!Array.isArray(items) || items.length === 0) {
    throw new Error("No workspaces found for current user");
  }
  const firstId = items[0]?.workspace?.id;
  if (!firstId) {
    throw new Error("Workspace response is invalid");
  }
  saveSession(token, firstId);
}

async function loadTasks() {
  const tasks = await api("/tasks", { withWorkspace: true });
  renderTasks(Array.isArray(tasks) ? tasks : []);
}

function renderTasks(tasks) {
  tasksList.innerHTML = "";
  if (!tasks.length) {
    const empty = document.createElement("li");
    empty.textContent = "No tasks";
    tasksList.appendChild(empty);
    return;
  }

  for (const task of tasks) {
    const li = document.createElement("li");
    li.className = "task-item";
    li.innerHTML = `
      <div>
        <strong>${task.title}</strong>
        <div class="meta">status: ${task.status}, priority: ${task.priority}</div>
      </div>
      <div class="actions">
        <button type="button" data-action="rename">Rename</button>
        <button type="button" data-action="in-progress">Mark in progress</button>
      </div>
    `;

    const renameBtn = li.querySelector('[data-action="rename"]');
    const markInProgressBtn = li.querySelector('[data-action="in-progress"]');

    renameBtn.addEventListener("click", async () => {
      const nextTitle = window.prompt("New title:", task.title);
      if (!nextTitle || !nextTitle.trim()) {
        return;
      }
      try {
        await api(`/tasks/${task.id}`, {
          method: "PATCH",
          withWorkspace: true,
          body: { title: nextTitle.trim() },
        });
        setStatus("Task renamed");
        await loadTasks();
      } catch (error) {
        setStatus(error.message, true);
      }
    });

    markInProgressBtn.addEventListener("click", async () => {
      try {
        await api(`/tasks/${task.id}`, {
          method: "PATCH",
          withWorkspace: true,
          body: { status: "in_progress" },
        });
        setStatus("Task updated");
        await loadTasks();
      } catch (error) {
        setStatus(error.message, true);
      }
    });

    tasksList.appendChild(li);
  }
}

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const formData = new FormData(registerForm);
    const payload = {
      username: String(formData.get("username") || "").trim(),
      email: String(formData.get("email") || "").trim(),
      password: String(formData.get("password") || ""),
      workspace_name: String(formData.get("workspace_name") || "").trim(),
    };
    const result = await api("/auth/register", { method: "POST", body: payload });
    saveSession(result.access_token, workspaceId);
    await loadFirstWorkspace();
    setStatus("Registered and workspace selected");
  } catch (error) {
    setStatus(error.message, true);
  }
});

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const formData = new FormData(loginForm);
    const payload = {
      email: String(formData.get("email") || "").trim(),
      password: String(formData.get("password") || ""),
    };
    const result = await api("/auth/login", { method: "POST", body: payload });
    saveSession(result.access_token, workspaceId);
    await loadFirstWorkspace();
    setStatus("Logged in and workspace selected");
  } catch (error) {
    setStatus(error.message, true);
  }
});

loadTasksBtn.addEventListener("click", async () => {
  try {
    await loadTasks();
    setStatus("Tasks loaded");
  } catch (error) {
    setStatus(error.message, true);
  }
});

createTaskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const formData = new FormData(createTaskForm);
    const payload = {
      title: String(formData.get("title") || "").trim(),
      priority: Number(formData.get("priority") || 3),
    };
    await api("/tasks", { method: "POST", withWorkspace: true, body: payload });
    createTaskForm.reset();
    document.getElementById("task-priority").value = "3";
    setStatus("Task created");
    await loadTasks();
  } catch (error) {
    setStatus(error.message, true);
  }
});

clearSessionBtn.addEventListener("click", () => {
  saveSession("", "");
  tasksList.innerHTML = "";
  setStatus("Session cleared");
});

refreshSessionView();

if (token && workspaceId) {
  loadTasks().catch((error) => {
    setStatus(error.message, true);
  });
}
