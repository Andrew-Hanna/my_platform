import { Link, useNavigate } from "react-router-dom";
import { apiPost } from "../lib/api";
import { useAuth } from "../lib/auth";
import { linksForRole } from "./navLinks";

const barStyle = {
  display: "flex",
  flexWrap: "wrap" as const,
  gap: 16,
  alignItems: "center",
  padding: "12px 16px",
  borderBottom: "1px solid #2a2e36",
  fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
};

export default function NavBar() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const links = linksForRole(user?.role ?? null);

  async function logout() {
    try {
      await apiPost("/auth/logout");
    } finally {
      setUser(null);
      navigate("/login");
    }
  }

  return (
    <nav aria-label="Main" style={barStyle}>
      {links.map((link) => (
        <Link key={link.to} to={link.to}>
          {link.label}
        </Link>
      ))}
      {user && (
        <button
          type="button"
          onClick={logout}
          style={{ marginLeft: "auto", cursor: "pointer" }}
        >
          Log out
        </button>
      )}
    </nav>
  );
}
