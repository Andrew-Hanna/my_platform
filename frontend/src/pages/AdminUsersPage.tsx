import { useEffect, useState } from "react";
import { apiGet, apiSend, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { field, page } from "./styles";

const ROLES = ["student", "assistant", "instructor", "admin"];

type AdminUser = {
  id: number;
  name: string;
  email: string;
  role: string;
  status: string;
};
type UserList = { items: AdminUser[]; total: number };

export default function AdminUsersPage() {
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams({ page_size: "100" });
    if (query.trim()) params.set("q", query.trim());
    apiGet<UserList>(`/admin/users?${params.toString()}`)
      .then((data) => setUsers(data.items))
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load users.",
        ),
      );
  }, [query]);

  async function changeRole(user: AdminUser, role: string) {
    setError("");
    try {
      const updated = await apiSend<{ id: number; role: string }>(
        "PATCH",
        `/admin/users/${user.id}/role`,
        { role },
      );
      setUsers((list) =>
        list.map((item) =>
          item.id === user.id ? { ...item, role: updated.role } : item,
        ),
      );
    } catch (err: unknown) {
      setError(
        err instanceof ApiError ? err.message : "Could not change the role.",
      );
    }
  }

  return (
    <main
      style={{
        ...page,
        maxWidth: 900,
        width: "100%",
        boxSizing: "border-box",
        minWidth: 0,
      }}
    >
      <h1 style={{ fontSize: 22 }}>Users</h1>
      {error && <Notice tone="error">{error}</Notice>}
      <label>
        Search users
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Name or email"
          style={{ ...field, maxWidth: 360 }}
        />
      </label>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th align="left">Name</th>
              <th align="left">Email</th>
              <th align="left">Role</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td>{user.name}</td>
                <td>{user.email}</td>
                <td>
                  <select
                    aria-label={`Role for ${user.name}`}
                    value={user.role}
                    onChange={(event) => changeRole(user, event.target.value)}
                  >
                    {ROLES.map((role) => (
                      <option key={role} value={role}>
                        {role}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
