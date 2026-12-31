import { FormEvent, useState } from "react";
import { LockKeyhole, UserRound, ArrowRight, ShieldCheck } from "lucide-react";
import { ApiError } from "@/network/http";
import { login } from "@/network/api";
import "@/styles/admin-login.css";

export default function AdminLogin({ onSuccess }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      const result = await login({ username: username.trim(), password });
      onSuccess(result);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Tidak dapat terhubung ke server. Silakan coba lagi.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="admin-login">
      <header className="admin-login__topbar">
        <div className="admin-login__brand">
          <div className="admin-login__crest" aria-hidden="true">
            <ShieldCheck size={22} strokeWidth={1.8} />
          </div>
          <div className="admin-login__identity">
            <span className="admin-login__university">
              Universitas Diponegoro
            </span>
            <span className="admin-login__unit">
              Perpustakaan Terpadu &middot; Sistem VECTRA
            </span>
          </div>
        </div>
        <span className="admin-login__portal">Portal Admin</span>
      </header>

      <main className="admin-login__main">
        <section className="admin-login__card" aria-labelledby="admin-login-title">
          <div className="admin-login__card-header">
            <span className="admin-login__eyebrow">Akses Terbatas</span>
            <h1 id="admin-login-title">Masuk ke Panel Administrasi</h1>
            <p>
              Gunakan akun administrator yang terdaftar untuk mengelola data
              perpustakaan dan memantau aktivitas sistem.
            </p>
          </div>

          <form className="admin-login__form" onSubmit={handleSubmit}>
            <label className="admin-login__field">
              <span className="admin-login__label">Nama Pengguna</span>
              <span className="admin-login__input-wrap">
                <UserRound size={17} className="admin-login__input-icon" />
                <input
                  type="text"
                  name="username"
                  autoComplete="username"
                  placeholder="Masukkan nama pengguna"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                  disabled={submitting}
                />
              </span>
            </label>

            <label className="admin-login__field">
              <span className="admin-login__label">Kata Sandi</span>
              <span className="admin-login__input-wrap">
                <LockKeyhole size={17} className="admin-login__input-icon" />
                <input
                  type="password"
                  name="password"
                  autoComplete="current-password"
                  placeholder="Masukkan kata sandi"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  disabled={submitting}
                />
              </span>
            </label>

            {error && (
              <div className="admin-login__error" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="admin-login__submit"
              disabled={submitting}
            >
              <span>{submitting ? "Memverifikasi..." : "Masuk"}</span>
              {!submitting && <ArrowRight size={17} />}
            </button>
          </form>

          <p className="admin-login__notice">
            Aktivitas masuk tercatat dan hanya untuk pengguna berwenang.
          </p>
        </section>
      </main>

      <footer className="admin-login__footer">
        <span>&copy; {new Date().getFullYear()} Universitas Diponegoro</span>
        <span>VECTRA &middot; Asisten Perpustakaan Berbasis Suara</span>
      </footer>
    </div>
  );
}
