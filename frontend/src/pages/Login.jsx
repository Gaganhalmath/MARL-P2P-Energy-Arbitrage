import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Eye, EyeOff, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { hasDemoSession, startDemoSession } from "../auth/demoSession";
import "../styles/login.css";

const DEMO_USERNAME = "admin";
const DEMO_PASSWORD = "solarx-demo";

export default function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const reduceMotion = useReducedMotion();
  const navigate = useNavigate();

  if (hasDemoSession()) return <Navigate to="/dashboard" replace />;

  async function submit(event) {
    event.preventDefault();
    if (isSubmitting) return;
    setError("");
    setIsSubmitting(true);
    await new Promise((resolve) => window.setTimeout(resolve, 360));
    if (username === DEMO_USERNAME && password === DEMO_PASSWORD) {
      startDemoSession();
      navigate("/dashboard", { replace: true });
      return;
    }
    setError("Those details did not match the demo access credentials.");
    setIsSubmitting(false);
  }

  return (
    <motion.main
      className="login-page"
      initial={reduceMotion ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: reduceMotion ? 0 : 0.35 }}
    >
      <div className="login-network" aria-hidden="true">
        <div className="network-grid" />
        <div className="network-routes">
          <i /><i /><i /><i /><i />
        </div>
        <div className="solar-node"><i /><b /><span /></div>
      </div>

      <motion.section
        className="login-card"
        aria-labelledby="login-heading"
        initial={reduceMotion ? false : { opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: reduceMotion ? 0 : 0.4 }}
      >
        <header className="login-brand">
          <span className="login-brand-name">SOLAR<span>X</span></span>
          <span className="login-brand-caption">ENERGY EXCHANGE</span>
        </header>
        <div className="login-heading-block">
          <p className="login-eyebrow">ADMIN CONSOLE</p>
          <h1 id="login-heading">Sign in to monitor the live energy market.</h1>
        </div>

        <form className="login-form" onSubmit={submit}>
          <div className="login-field">
            <label htmlFor="demo-username">Username</label>
            <input
              autoComplete="username"
              autoFocus
              id="demo-username"
              name="username"
              onChange={(event) => { setUsername(event.target.value); setError(""); }}
              required
              value={username}
            />
          </div>
          <div className="login-field">
            <label htmlFor="demo-password">Password</label>
            <div className="login-password-field">
              <input
                autoComplete="current-password"
                id="demo-password"
                name="password"
                onChange={(event) => { setPassword(event.target.value); setError(""); }}
                required
                type={showPassword ? "text" : "password"}
                value={password}
              />
              <button
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                className="password-visibility"
                onClick={() => setShowPassword((visible) => !visible)}
                type="button"
              >
                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
              </button>
            </div>
          </div>
          {error && <p className="login-error" role="alert">{error}</p>}
          <button className="login-submit" disabled={isSubmitting} type="submit">
            {isSubmitting
              ? <><LoaderCircle className="login-spinner" size={17} /> Checking access</>
              : <>Enter command center <ArrowRight size={17} /></>}
          </button>
        </form>

        <footer className="login-demo-details">
          <p className="demo-access-label">DEMO ACCESS — NOT PRODUCTION AUTHENTICATION</p>
          <p>Demo login: <code>admin</code> / <code>solarx-demo</code></p>
        </footer>
      </motion.section>
    </motion.main>
  );
}