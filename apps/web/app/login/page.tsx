export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string; next?: string }> }) {
  const { error, next } = await searchParams;
  return <main className="login-shell">
    <section className="login-card" aria-labelledby="login-title">
      <p className="eyebrow">CCTV EDGE · PRIVATE CONSOLE</p>
      <h1 id="login-title">Your cameras stay local.</h1>
      <p className="muted">Sign in to view the protected dashboard. Raw camera services are never exposed to this browser.</p>
      {error ? <p className="error" role="alert">Incorrect credentials. Try again.</p> : null}
      <form action="/api/auth/login" method="post" className="login-form">
        <input type="hidden" name="next" value={next || "/"} />
        <label>Username<input name="username" autoComplete="username" required /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button type="submit">Unlock dashboard</button>
      </form>
    </section>
  </main>;
}
