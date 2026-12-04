import { Link, NavLink, useNavigate } from "react-router-dom";
import { apiPost } from "../lib/api";
import { useAuth } from "../lib/auth";
import { linksForRole } from "./navLinks";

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
    <header className="site-header">
      <nav aria-label="Main" className="site-nav">
        <Link to={user ? "/" : "/courses"} className="site-brand">
          LMS
        </Link>
        <ul className="site-links">
          {links.map((link) => (
            <li key={link.to}>
              <NavLink to={link.to} end={link.to === "/"} className="site-link">
                {link.label}
              </NavLink>
            </li>
          ))}
        </ul>
        {user && (
          <div className="site-user">
            <span>{user.name}</span>
            <button type="button" onClick={logout} className="site-logout">
              Log out
            </button>
          </div>
        )}
      </nav>
    </header>
  );
}
