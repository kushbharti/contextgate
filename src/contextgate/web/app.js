// ContextGate web app. Plain JavaScript, no libraries.
// The access token lives only in this variable, so reloading the page logs you out.

var accessToken = "";
var me = null; // who is logged in (from /auth/me)
var pollTimer = null; // refreshes the document list while files are processing
var currentTab = "";
var chosenFile = null; // the file picked for upload
var asking = false;

// ---------- small helpers ----------

function $(id) {
  return document.getElementById(id);
}
function show(id) {
  $(id).classList.remove("hidden");
}
function hide(id) {
  $(id).classList.add("hidden");
}
function setText(id, text) {
  $(id).textContent = text;
}
function has(scope) {
  return me !== null && me.scopes.indexOf(scope) !== -1;
}

// textContent is used for all text (never innerHTML), so text from documents can never run as code
function make(tag, className, text) {
  var element = document.createElement(tag);
  if (className) {
    element.className = className;
  }
  if (text !== undefined) {
    element.textContent = text;
  }
  return element;
}

// line icons (lucide style, 18px, stroke 1.5). These are fixed strings written here, not user text.
var ICONS = {
  ask: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  docs: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M16 13H8"/><path d="M16 17H8"/><path d="M10 9H8"/>',
  team: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
};

function icon(name) {
  var holder = make("span", "icon");
  holder.innerHTML =
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">' +
    ICONS[name] +
    "</svg>";
  return holder;
}

function toast(message, isError) {
  var box = $("toast");
  box.textContent = message;
  box.className = "toast show" + (isError ? " bad" : "");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(function () {
    box.className = "toast";
  }, 3500);
}

function errorMessage(data, status) {
  if (data && typeof data.message === "string") {
    return data.message;
  }
  if (data && typeof data.detail === "string") {
    return data.detail;
  }
  if (data && data.error && data.error.message) {
    return data.error.message;
  }
  if (status === 422) {
    return "Please check what you typed and try again.";
  }
  if (status === 429) {
    return "Too many requests. Please wait a minute.";
  }
  return "Something went wrong.";
}

function formatDate(text) {
  return new Date(text).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function formatSize(bytes) {
  if (bytes < 1024 * 1024) {
    return Math.round(bytes / 1024) + " KB";
  }
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

// one function for every call to the API
async function callApi(method, url, body, formData) {
  var options = { method: method, headers: {} };
  if (accessToken) {
    options.headers["Authorization"] = "Bearer " + accessToken;
  }
  if (formData) {
    options.body = formData; // the browser sets the content type for files
  } else if (body) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  var response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    return {
      ok: false,
      status: 0,
      data: { message: "Cannot reach the server." },
    };
  }
  var data = await response.json().catch(function () {
    return {};
  });

  if (response.status === 401 && accessToken) {
    logout("Your session ended. Please log in again.");
  }
  return { ok: response.ok, status: response.status, data: data };
}

// ---------- login and logout ----------

async function login() {
  setText("login-error", "");
  var button = $("login-button");
  button.disabled = true;
  button.textContent = "Logging in";

  var result = await callApi("POST", "/auth/login", {
    tenant_slug: $("tenant").value.trim(),
    email: $("email").value.trim(),
    password: $("password").value,
  });

  button.disabled = false;
  button.textContent = "Log in";

  if (!result.ok) {
    if (result.status === 401) {
      setText("login-error", "Wrong organization, email or password.");
    } else {
      setText("login-error", errorMessage(result.data, result.status));
    }
    return;
  }

  accessToken = result.data.access_token;
  $("password").value = "";

  var profile = await callApi("GET", "/auth/me");
  if (!profile.ok) {
    logout("Could not load your profile.");
    return;
  }
  me = profile.data;
  me.scopes = me.scopes || [];
  if (!me.email) {
    me.email = $("email").value.trim();
  }
  me.org = $("tenant").value.trim();
  startApp();
}

function logout(message) {
  accessToken = "";
  me = null;
  chosenFile = null;
  clearTimeout(pollTimer);
  $("chat").textContent = "";
  show("welcome");
  hide("app-view");
  show("login-view");
  setText("login-error", message || "");
}

function startApp() {
  hide("login-view");
  show("app-view");

  setText("who-name", me.full_name || me.email);
  setText("who-org", me.org);

  // upload box only for people who may write documents
  if (has("documents:write")) {
    show("upload-card");
  } else {
    hide("upload-card");
  }

  buildTabs();
}

// ---------- navigation ----------

var PAGES = {
  ask: {
    title: "Ask",
    sub: "Answers come only from documents you are allowed to read",
  },
  docs: { title: "Documents", sub: "Files you can read, and files you add" },
  team: { title: "Team", sub: "Invite people and manage who has access" },
  none: { title: "ContextGate", sub: "" },
};

function buildTabs() {
  var tabs = [];
  if (has("answer:ask") || has("search:query")) {
    tabs.push({ id: "ask", label: "Ask" });
  }
  if (has("documents:read")) {
    tabs.push({ id: "docs", label: "Documents" });
  }
  if (has("users:manage")) {
    tabs.push({ id: "team", label: "Team" });
  }

  var bar = $("nav");
  bar.textContent = "";
  tabs.forEach(function (tab) {
    var button = make("button");
    button.id = "tabbtn-" + tab.id;
    button.appendChild(icon(tab.id));
    button.appendChild(document.createTextNode(tab.label));
    button.addEventListener("click", function () {
      showTab(tab.id);
    });
    bar.appendChild(button);
  });

  showTab(tabs.length === 0 ? "none" : tabs[0].id);
}

function showTab(id) {
  currentTab = id;
  clearTimeout(pollTimer);
  ["ask", "docs", "team", "none"].forEach(function (name) {
    hide("tab-" + name);
    var button = $("tabbtn-" + name);
    if (button) {
      button.classList.remove("active");
    }
  });
  show("tab-" + id);
  var active = $("tabbtn-" + id);
  if (active) {
    active.classList.add("active");
  }

  setText("page-title", PAGES[id].title);
  setText("page-sub", PAGES[id].sub);

  if (id === "docs") {
    loadDocuments();
  }
  if (id === "team") {
    loadInvitations();
    loadUsers();
  }
}

// ---------- ask ----------

function addUserMessage(text) {
  hide("welcome");
  var row = make("div", "msg user");
  row.appendChild(make("div", "bubble", text));
  $("chat").appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
}

function addThinking() {
  hide("welcome");
  var row = make("div", "msg bot");
  var line = make("div", "status-line");
  var dots = make("span", "dots");
  dots.appendChild(make("span"));
  dots.appendChild(make("span"));
  dots.appendChild(make("span"));
  line.appendChild(dots);
  line.appendChild(document.createTextNode("Searching your documents"));
  row.appendChild(line);
  $("chat").appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
  return row;
}

function addError(text) {
  var row = make("div", "msg error");
  row.appendChild(make("div", "answer", text));
  $("chat").appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
}

function addAnswer(text, found, sources) {
  var row = make("div", "msg bot");
  row.appendChild(make("div", found ? "answer" : "answer notfound", text));

  if (sources.length > 0) {
    var box = make("div", "sources");
    box.appendChild(
      make(
        "div",
        "label",
        sources.length === 1 ? "1 source" : sources.length + " sources",
      ),
    );
    var list = make("div", "source-list");
    sources.forEach(function (source) {
      var details = make("details", "source");
      var summary = make("summary");
      var head = make("div");
      head.appendChild(make("div", "title", source.document_title));
      var parts = [];
      if (source.heading) {
        parts.push(source.heading);
      }
      if (source.page_number) {
        parts.push("page " + source.page_number);
      }
      if (parts.length > 0) {
        head.appendChild(make("div", "mono ref", parts.join(", ")));
      }
      summary.appendChild(head);
      details.appendChild(summary);
      details.appendChild(make("div", "text", source.content));
      list.appendChild(details);
    });
    box.appendChild(list);
    row.appendChild(box);
  }

  $("chat").appendChild(row);
  row.scrollIntoView({ behavior: "smooth", block: "end" });
}

async function askQuestion(text) {
  var question = (text || $("question").value).trim();
  if (question === "" || asking) {
    return;
  }

  asking = true;
  $("question").value = "";
  addUserMessage(question);
  var thinking = addThinking();

  // people with only the search scope get matching passages instead of an answer
  var canAsk = has("answer:ask");
  var result;
  if (canAsk) {
    result = await callApi("POST", "/ask", { question: question });
  } else {
    result = await callApi("POST", "/search", { query: question, limit: 5 });
  }
  thinking.remove();
  asking = false;
  if (!accessToken) {
    return;
  } // logged out while waiting

  if (!result.ok) {
    if (result.status === 403) {
      addError("You do not have permission to do this.");
    } else {
      addError(errorMessage(result.data, result.status));
    }
    return;
  }

  if (canAsk) {
    addAnswer(result.data.answer, result.data.found, result.data.sources);
  } else if (result.data.results.length > 0) {
    addAnswer("These passages match your search.", true, result.data.results);
  } else {
    addAnswer("Nothing matches your search.", false, []);
  }
}

// ---------- documents ----------

function documentState(doc) {
  var version = doc.latest_version;
  return version && version.status ? version.status : "uploaded";
}

function statusTag(doc) {
  var state = documentState(doc);
  if (state === "ready") {
    return make("span", "status ready", "Ready");
  }
  if (state === "failed") {
    return make("span", "status failed", "Failed");
  }
  return make("span", "status busy", "Processing");
}

function isBusy(doc) {
  var state = documentState(doc);
  return state === "uploaded" || state === "processing";
}

function fileKind(doc) {
  var version = doc.latest_version;
  var name = version && version.filename ? version.filename : "";
  var dot = name.lastIndexOf(".");
  return dot === -1
    ? "DOC"
    : name
        .slice(dot + 1)
        .toUpperCase()
        .slice(0, 4);
}

async function loadDocuments() {
  setText("docs-error", "");
  var result = await callApi("GET", "/documents?limit=100");
  if (!result.ok) {
    setText("docs-error", errorMessage(result.data, result.status));
    return;
  }
  renderDocuments(result.data);

  // keep refreshing while any file is still being processed
  clearTimeout(pollTimer);
  if (result.data.some(isBusy) && currentTab === "docs") {
    pollTimer = setTimeout(loadDocuments, 4000);
  }
}

function renderDocuments(documents) {
  var list = $("doc-list");
  list.textContent = "";
  $("doc-empty").style.display = documents.length === 0 ? "block" : "none";

  documents.forEach(function (doc) {
    var row = make("div", "doc");
    row.appendChild(make("div", "doc-icon", fileKind(doc)));

    var info = make("div");
    info.appendChild(make("div", "doc-title", doc.title));
    var meta = make("div", "doc-meta");
    meta.appendChild(make("span", "mono", formatDate(doc.created_at)));
    meta.appendChild(
      make(
        "span",
        "mono",
        doc.visibility === "tenant" ? "Everyone" : "Restricted",
      ),
    );
    meta.appendChild(
      make("span", "mono", doc.is_owner ? "Yours" : "Shared with you"),
    );
    info.appendChild(meta);
    row.appendChild(info);

    row.appendChild(statusTag(doc));

    if (doc.is_owner && has("documents:delete")) {
      var remove = make("button", "btn quiet danger", "Delete");
      remove.addEventListener("click", function () {
        deleteDocument(doc);
      });
      row.appendChild(remove);
    } else {
      row.appendChild(make("span"));
    }
    list.appendChild(row);
  });
}

async function deleteDocument(doc) {
  if (!confirm('Delete "' + doc.title + '"? This cannot be undone.')) {
    return;
  }
  var result = await callApi("DELETE", "/documents/" + doc.id);
  if (!result.ok) {
    toast(errorMessage(result.data, result.status), true);
    return;
  }
  toast("Document deleted");
  loadDocuments();
}

// ----- upload -----

var allowedTypes = ["pdf", "docx", "txt", "md"];
var maxBytes = 20 * 1024 * 1024;

function chooseFile(file) {
  setText("upload-error", "");
  if (!file) {
    return;
  }
  var extension = file.name.split(".").pop().toLowerCase();
  if (allowedTypes.indexOf(extension) === -1) {
    setText("upload-error", "Only PDF, DOCX, TXT and MD files are allowed.");
    return;
  }
  if (file.size === 0) {
    setText("upload-error", "This file is empty.");
    return;
  }
  if (file.size > maxBytes) {
    setText("upload-error", "This file is bigger than 20 MB.");
    return;
  }
  chosenFile = file;
  setText("file-name", file.name + " (" + formatSize(file.size) + ")");
  $("upload-button").disabled = false;
}

async function uploadDocument() {
  if (chosenFile === null) {
    return;
  }
  setText("upload-error", "");
  var button = $("upload-button");
  button.disabled = true;
  button.textContent = "Uploading";

  var form = new FormData();
  form.append("file", chosenFile);
  var title = $("doc-title").value.trim();
  if (title !== "") {
    form.append("title", title);
  }
  form.append("visibility", $("doc-visibility").value);

  var result = await callApi("POST", "/documents", null, form);
  button.textContent = "Upload";

  if (!result.ok) {
    button.disabled = false;
    setText("upload-error", errorMessage(result.data, result.status));
    return;
  }

  toast("Uploaded. Processing has started.");
  chosenFile = null;
  setText("file-name", "");
  $("doc-title").value = "";
  $("file-input").value = "";
  loadDocuments();
}

// ---------- team (admin) ----------

async function invite() {
  setText("invite-error", "");
  hide("link-box");
  var result = await callApi("POST", "/users/invitations", {
    email: $("invite-email").value.trim(),
    full_name: $("invite-name").value.trim(),
    role: $("invite-role").value.trim(),
  });
  if (!result.ok) {
    if (result.status === 403) {
      setText("invite-error", "You are not allowed to give this role.");
    } else {
      setText("invite-error", errorMessage(result.data, result.status));
    }
    return;
  }
  var link =
    window.location.origin +
    "/app/accept.html?token=" +
    encodeURIComponent(result.data.invitation_token);
  $("invite-link").value = link;
  show("link-box");
  $("invite-email").value = "";
  $("invite-name").value = "";
  loadInvitations();
}

async function copyLink() {
  var field = $("invite-link");
  field.select();
  try {
    await navigator.clipboard.writeText(field.value);
    toast("Link copied");
  } catch (error) {
    toast("Press Ctrl+C to copy the link");
  }
}

function addCell(row, content, className) {
  var cell = make("td", className || "");
  if (typeof content === "string") {
    cell.textContent = content;
  } else {
    cell.appendChild(content);
  }
  row.appendChild(cell);
}

async function loadInvitations() {
  setText("invitation-error", "");
  var result = await callApi("GET", "/users/invitations");
  if (!result.ok) {
    setText("invitation-error", errorMessage(result.data, result.status));
    return;
  }
  var body = $("invitation-rows");
  body.textContent = "";
  result.data.forEach(function (item) {
    var row = make("tr");
    addCell(row, item.email);
    addCell(row, make("span", "mono", item.role));
    addCell(row, make("span", "mono", formatDate(item.expires_at)));
    var cancel = make("button", "btn quiet danger", "Cancel");
    cancel.addEventListener("click", function () {
      cancelInvitation(item.id);
    });
    addCell(row, cancel);
    body.appendChild(row);
  });
  $("invitation-empty").style.display =
    result.data.length === 0 ? "block" : "none";
}

async function cancelInvitation(id) {
  var result = await callApi("DELETE", "/users/invitations/" + id);
  if (!result.ok) {
    toast(errorMessage(result.data, result.status), true);
    return;
  }
  loadInvitations();
}

async function loadUsers() {
  setText("user-error", "");
  var result = await callApi("GET", "/users?limit=200");
  if (!result.ok) {
    setText("user-error", errorMessage(result.data, result.status));
    return;
  }
  var body = $("user-rows");
  body.textContent = "";
  result.data.forEach(function (user) {
    var row = make("tr");
    addCell(row, user.full_name || user.email);
    addCell(row, make("span", "mono", user.roles.join(", ") || "no role"));
    addCell(
      row,
      make(
        "span",
        user.is_active ? "status active" : "status off",
        user.is_active ? "Active" : "Switched off",
      ),
    );

    if (user.email.toLowerCase() === me.email.toLowerCase()) {
      addCell(row, make("span", "mono", "You"));
    } else if (user.is_active) {
      var off = make("button", "btn quiet danger", "Switch off");
      off.addEventListener("click", function () {
        changeUser(user.id, "deactivate");
      });
      addCell(row, off);
    } else {
      var on = make("button", "btn quiet good", "Switch on");
      on.addEventListener("click", function () {
        changeUser(user.id, "activate");
      });
      addCell(row, on);
    }
    body.appendChild(row);
  });
}

async function changeUser(userId, action) {
  var result = await callApi("POST", "/users/" + userId + "/" + action);
  if (!result.ok) {
    toast(errorMessage(result.data, result.status), true);
    return;
  }
  loadUsers();
}

// ---------- connect buttons ----------

$("login-button").addEventListener("click", login);
$("password").addEventListener("keydown", function (event) {
  if (event.key === "Enter") {
    login();
  }
});
$("logout-button").addEventListener("click", function () {
  logout("");
});

$("ask-button").addEventListener("click", function () {
  askQuestion();
});
$("question").addEventListener("keydown", function (event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    askQuestion();
  }
});
document.querySelectorAll(".suggest button").forEach(function (item) {
  item.addEventListener("click", function () {
    askQuestion(item.firstChild.textContent);
  });
});

var dropzone = $("dropzone");
dropzone.addEventListener("click", function () {
  $("file-input").click();
});
$("file-input").addEventListener("change", function (event) {
  chooseFile(event.target.files[0]);
});
dropzone.addEventListener("dragover", function (event) {
  event.preventDefault();
  dropzone.classList.add("over");
});
dropzone.addEventListener("dragleave", function () {
  dropzone.classList.remove("over");
});
dropzone.addEventListener("drop", function (event) {
  event.preventDefault();
  dropzone.classList.remove("over");
  chooseFile(event.dataTransfer.files[0]);
});
$("upload-button").addEventListener("click", uploadDocument);

$("invite-button").addEventListener("click", invite);
$("copy-button").addEventListener("click", copyLink);
