import { useEffect, useState } from "react";

import {
  clearAnswerCache,
  createAdminUser,
  createQA,
  deleteAdminUser,
  deleteQA,
  getAnswerStats,
  listActivityLogs,
  listAdminUsers,
  listQA,
  listQuestions,
  updateQA,
  uploadQAImage,
} from "@/network/api";
import "@/styles/admin-dashboard.css";

function tokenPayload() {
  try {
    const token = localStorage.getItem("vectra_admin_token") || "";
    const encoded = token.split(".")[1];
    if (!encoded) return null;
    const normalized = encoded.replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(window.atob(normalized));
  } catch {
    return null;
  }
}

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("id-ID");
}

function emptyQAForm() {
  return { question: "", answers: "", image: "", links: "" };
}

export default function AdminDashboard({ onLogout }) {
  const payload = tokenPayload();
  const role = payload?.role || "admin";
  const username = payload?.username || `user-${payload?.sub || "?"}`;
  const isSuperadmin = role === "superadmin";

  const [stats, setStats] = useState(null);
  const [qaData, setQaData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
  });
  const [qaPage, setQaPage] = useState(1);
  const [qaSearch, setQaSearch] = useState("");
  const [qaSortBy, setQaSortBy] = useState("question");
  const [qaSortOrder, setQaSortOrder] = useState("asc");
  const [form, setForm] = useState(emptyQAForm());
  const [editingId, setEditingId] = useState(null);
  const [questionFilter, setQuestionFilter] = useState("");
  const [questionPage, setQuestionPage] = useState(1);
  const [questionData, setQuestionData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
  });
  const [activityPage, setActivityPage] = useState(1);
  const [activityData, setActivityData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
  });
  const [users, setUsers] = useState([]);
  const [newAdmin, setNewAdmin] = useState({
    username: "",
    email: "",
    password: "",
  });
  const [busy, setBusy] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refreshStats = async () => {
    setStats(await getAnswerStats());
  };

  const refreshQA = async (
    page = qaPage,
    search = qaSearch,
    sortBy = qaSortBy,
    sortOrder = qaSortOrder
  ) => {
    setQaData(await listQA(page, 10, search, sortBy, sortOrder));
  };

  const refreshActivity = async (page = activityPage) => {
    setActivityData(await listActivityLogs(page, 10));
  };

  const refreshQuestions = async (
    page = questionPage,
    confidence = questionFilter
  ) => {
    setQuestionData(await listQuestions(confidence, page, 10));
  };

  const refreshUsers = async () => {
    if (!isSuperadmin) return;
    setUsers(await listAdminUsers());
  };

  const run = async (action, message) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      if (message) setNotice(message);
    } catch (err) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    run(async () => {
      await refreshStats();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      run(async () => {
        await refreshQA(qaPage, qaSearch, qaSortBy, qaSortOrder);
      });
    }, qaSearch ? 250 : 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qaPage, qaSearch, qaSortBy, qaSortOrder]);

  useEffect(() => {
    run(async () => {
      await refreshActivity(activityPage);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activityPage]);

  useEffect(() => {
    run(async () => {
      await refreshQuestions(questionPage, questionFilter);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [questionPage, questionFilter]);

  useEffect(() => {
    run(async () => {
      await refreshUsers();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submitQA = async (event) => {
    event.preventDefault();
    const payloadQA = {
      question: form.question.trim(),
      answers: form.answers.trim(),
      image: form.image.trim() || null,
      link: form.links
        .split(/\r?\n/)
        .map((item) => item.trim())
        .filter(Boolean),
    };
    await run(async () => {
      if (editingId) {
        await updateQA(editingId, payloadQA);
      } else {
        await createQA(payloadQA);
      }
      setForm(emptyQAForm());
      setEditingId(null);
      await refreshQA(qaPage);
      await refreshStats();
      await refreshActivity(activityPage);
    }, editingId ? "Q&A diperbarui." : "Q&A ditambahkan.");
  };

  const handleImageUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploadingImage(true);
    setError("");
    setNotice("");
    try {
      const result = await uploadQAImage(file);
      setForm((prev) => ({ ...prev, image: result.url }));
      setNotice("Gambar berhasil diunggah.");
    } catch (err) {
      setError(err?.message || String(err));
    } finally {
      setUploadingImage(false);
      event.target.value = "";
    }
  };

  const startEdit = (item) => {
    setEditingId(item.id);
    setForm({
      question: item.question,
      answers: item.answers,
      image: item.image || "",
      links: (item.link || []).join("\n"),
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const removeQA = (item) => {
    if (!window.confirm(`Hapus Q&A ini?\n\n${item.question}`)) return;
    run(async () => {
      await deleteQA(item.id);
      await refreshQA(qaPage);
      await refreshActivity(activityPage);
    }, "Q&A dihapus.");
  };

  const submitAdmin = async (event) => {
    event.preventDefault();
    await run(async () => {
      await createAdminUser(newAdmin);
      setNewAdmin({ username: "", email: "", password: "" });
      await refreshUsers();
      await refreshActivity(activityPage);
    }, "Akun admin dibuat.");
  };

  const removeAdmin = (user) => {
    if (!window.confirm(`Hapus akun admin ${user.username}?`)) return;
    run(async () => {
      await deleteAdminUser(user.id);
      await refreshUsers();
      await refreshActivity(activityPage);
    }, "Akun admin dihapus.");
  };

  const clearCache = () => {
    if (!window.confirm("Bersihkan semua cache jawaban?")) return;
    run(async () => {
      await clearAnswerCache();
      await refreshActivity(activityPage);
    }, "Cache jawaban dibersihkan.");
  };

  const qaTotalPages = Math.max(1, Math.ceil(qaData.total / qaData.page_size));
  const questionTotalPages = Math.max(
    1,
    Math.ceil(questionData.total / questionData.page_size)
  );
  const activityTotalPages = Math.max(
    1,
    Math.ceil(activityData.total / activityData.page_size)
  );

  return (
    <div className="admin-dash">
      <header className="admin-dash__header">
        <div>
          <h1>VECTRA Admin</h1>
          <p>
            {username} <span className="admin-dash__role">{role}</span>
          </p>
        </div>
        <div className="admin-dash__actions">
          <button type="button" onClick={clearCache} disabled={busy}>
            Clear Cache
          </button>
          <button type="button" className="danger" onClick={onLogout}>
            Logout
          </button>
        </div>
      </header>

      {error && (
        <div className="admin-dash__alert error" role="alert">
          {error}
        </div>
      )}
      {notice && <div className="admin-dash__alert success">{notice}</div>}

      <section className="admin-dash__stats">
        <div className="stat-card">
          <span>Total</span>
          <strong>{stats?.total_count ?? "-"}</strong>
        </div>
        <div className="stat-card">
          <span>Confident</span>
          <strong>{stats?.confident_count ?? "-"}</strong>
        </div>
        <div className="stat-card">
          <span>Unsure</span>
          <strong>{stats?.unsure_count ?? "-"}</strong>
        </div>
        <div className="stat-card stat-card--wide">
          <span>Updated</span>
          <strong>{formatDate(stats?.updated_at)}</strong>
        </div>
      </section>

      <section className="admin-dash__section">
        <h2>Q&A CRUD</h2>
        <div className="admin-dash__toolbar">
          <input
            type="search"
            placeholder="Search question or answer..."
            value={qaSearch}
            onChange={(e) => {
              setQaSearch(e.target.value);
              setQaPage(1);
            }}
            aria-label="Search Q&A"
          />
          <select
            value={qaSortBy}
            onChange={(e) => {
              setQaSortBy(e.target.value);
              setQaPage(1);
            }}
            aria-label="Sort Q&A by"
          >
            <option value="question">Sort: Question</option>
            <option value="answers">Sort: Answer</option>
            <option value="source">Sort: Source</option>
            <option value="created_at">Sort: Created date</option>
            <option value="updated_at">Sort: Updated date</option>
            <option value="id">Sort: ID</option>
          </select>
          <select
            value={qaSortOrder}
            onChange={(e) => {
              setQaSortOrder(e.target.value);
              setQaPage(1);
            }}
            aria-label="Sort order"
          >
            <option value="asc">Ascending</option>
            <option value="desc">Descending</option>
          </select>
        </div>
        <form className="admin-dash__form" onSubmit={submitQA}>
          <div className="admin-dash__field">
            <label htmlFor="qa-question">Question</label>
            <textarea
              id="qa-question"
              value={form.question}
              onChange={(e) => setForm({ ...form, question: e.target.value })}
              required
              rows={2}
            />
          </div>
          <div className="admin-dash__field">
            <label htmlFor="qa-answers">Answer</label>
            <textarea
              id="qa-answers"
              value={form.answers}
              onChange={(e) => setForm({ ...form, answers: e.target.value })}
              required
              rows={3}
            />
          </div>
          <div className="admin-dash__field">
            <label htmlFor="qa-image-file">Image upload (optional)</label>
            <input
              id="qa-image-file"
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif"
              onChange={handleImageUpload}
              disabled={busy || uploadingImage}
            />
            {uploadingImage && <span className="muted small">Uploading...</span>}
            {form.image && (
              <div className="admin-dash__image-preview">
                <img src={form.image} alt="Q&A preview" />
                <div className="admin-dash__image-meta">
                  <span className="muted small">{form.image}</span>
                  <button
                    type="button"
                    onClick={() => setForm({ ...form, image: "" })}
                    disabled={busy || uploadingImage}
                  >
                    Remove image
                  </button>
                </div>
              </div>
            )}
          </div>
          <div className="admin-dash__field">
            <label htmlFor="qa-links">Links (one per line, optional)</label>
            <textarea
              id="qa-links"
              value={form.links}
              onChange={(e) => setForm({ ...form, links: e.target.value })}
              rows={2}
            />
          </div>
          <div className="admin-dash__form-actions">
            <button type="submit" disabled={busy}>
              {editingId ? "Update Q&A" : "Create Q&A"}
            </button>
            {editingId && (
              <button
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setForm(emptyQAForm());
                }}
                disabled={busy}
              >
                Cancel
              </button>
            )}
          </div>
        </form>

        <div className="admin-dash__list">
          {qaData.items.length === 0 && <p className="muted">No entries.</p>}
          {qaData.items.map((item) => (
            <article key={item.id} className="admin-dash__card">
              <div className="admin-dash__card-head">
                <strong>{item.question}</strong>
                <span className="muted small">{item.id}</span>
              </div>
              <p>{item.answers}</p>
              <div className="admin-dash__meta">
                {item.image && <span>Image: {item.image}</span>}
                {item.link?.length > 0 && (
                  <span>Links: {item.link.join(", ")}</span>
                )}
                <span>Source: {item.source || "-"}</span>
                <span>Created: {formatDate(item.created_at)}</span>
                <span>Updated: {formatDate(item.updated_at)}</span>
              </div>
              <div className="admin-dash__card-actions">
                <button type="button" onClick={() => startEdit(item)} disabled={busy}>
                  Edit
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={() => removeQA(item)}
                  disabled={busy}
                >
                  Delete
                </button>
              </div>
            </article>
          ))}
        </div>
        <div className="admin-dash__pager">
          <button
            type="button"
            disabled={busy || qaPage <= 1}
            onClick={() => setQaPage((page) => page - 1)}
          >
            Previous
          </button>
          <span>
            Page {qaData.page} / {qaTotalPages} · {qaData.total} entries
          </span>
          <button
            type="button"
            disabled={busy || qaPage >= qaTotalPages}
            onClick={() => setQaPage((page) => page + 1)}
          >
            Next
          </button>
        </div>
      </section>

      <section className="admin-dash__section">
        <div className="admin-dash__section-head">
          <h2>Question Logs</h2>
          <select
            value={questionFilter}
            onChange={(e) => {
              setQuestionPage(1);
              setQuestionFilter(e.target.value);
            }}
            disabled={busy}
            aria-label="Filter confidence"
          >
            <option value="">All confidence</option>
            <option value="confident">Confident</option>
            <option value="unsure">Unsure</option>
          </select>
        </div>
        <div className="admin-dash__table-wrap">
          <table className="admin-dash__table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Question</th>
                <th>Confidence</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {questionData.items.map((item) => (
                <tr key={item.id}>
                  <td>{item.id}</td>
                  <td>{item.question}</td>
                  <td>
                    <span className={`badge ${item.confidence}`}>
                      {item.confidence}
                    </span>
                  </td>
                  <td>{formatDate(item.created_at)}</td>
                </tr>
              ))}
              {questionData.items.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    No questions logged.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="admin-dash__pager">
          <button
            type="button"
            disabled={busy || questionPage <= 1}
            onClick={() => setQuestionPage((page) => page - 1)}
          >
            Previous
          </button>
          <span>
            Page {questionData.page} / {questionTotalPages} ·{" "}
            {questionData.total} questions
          </span>
          <button
            type="button"
            disabled={busy || questionPage >= questionTotalPages}
            onClick={() => setQuestionPage((page) => page + 1)}
          >
            Next
          </button>
        </div>
      </section>

      <section className="admin-dash__section">
        <div className="admin-dash__section-head">
          <h2>Admin Activity Logs</h2>
          <button
            type="button"
            onClick={() => run(async () => refreshActivity(activityPage))}
            disabled={busy}
          >
            Refresh
          </button>
        </div>
        <div className="admin-dash__table-wrap">
          <table className="admin-dash__table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Role</th>
                <th>Action</th>
                <th>Status</th>
                <th>IP</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {activityData.items.map((item, index) => (
                <tr key={`${item.timestamp}-${index}`}>
                  <td>{formatDate(item.timestamp)}</td>
                  <td>{item.actor}</td>
                  <td>{item.role || "-"}</td>
                  <td>{item.action}</td>
                  <td>{item.status}</td>
                  <td>{item.ip || "-"}</td>
                  <td>{item.detail || "-"}</td>
                </tr>
              ))}
              {activityData.items.length === 0 && (
                <tr>
                  <td colSpan={7} className="muted">
                    No admin activity yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="admin-dash__pager">
          <button
            type="button"
            disabled={busy || activityPage <= 1}
            onClick={() => setActivityPage((page) => page - 1)}
          >
            Previous
          </button>
          <span>
            Page {activityData.page} / {activityTotalPages} ·{" "}
            {activityData.total} events
          </span>
          <button
            type="button"
            disabled={busy || activityPage >= activityTotalPages}
            onClick={() => setActivityPage((page) => page + 1)}
          >
            Next
          </button>
        </div>
      </section>

      <section className="admin-dash__section">
        <h2>Admin Accounts</h2>
        {!isSuperadmin ? (
          <p className="muted">Only superadmin can manage admin accounts.</p>
        ) : (
          <>
            <form className="admin-dash__form admin-dash__form--inline" onSubmit={submitAdmin}>
              <input
                placeholder="Username"
                value={newAdmin.username}
                onChange={(e) =>
                  setNewAdmin({ ...newAdmin, username: e.target.value })
                }
                required
              />
              <input
                placeholder="Email"
                type="email"
                value={newAdmin.email}
                onChange={(e) =>
                  setNewAdmin({ ...newAdmin, email: e.target.value })
                }
                required
              />
              <input
                placeholder="Password (min 8)"
                type="password"
                minLength={8}
                value={newAdmin.password}
                onChange={(e) =>
                  setNewAdmin({ ...newAdmin, password: e.target.value })
                }
                required
              />
              <button type="submit" disabled={busy}>
                Add Admin
              </button>
            </form>
            <div className="admin-dash__table-wrap">
              <table className="admin-dash__table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Username</th>
                    <th>Email</th>
                    <th>Role</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {users.map((user) => (
                    <tr key={user.id}>
                      <td>{user.id}</td>
                      <td>{user.username}</td>
                      <td>{user.email}</td>
                      <td>{user.role}</td>
                      <td>
                        {user.role === "admin" && (
                          <button
                            type="button"
                            className="danger"
                            onClick={() => removeAdmin(user)}
                            disabled={busy}
                          >
                            Delete
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
