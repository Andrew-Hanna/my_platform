import { useEffect, useState } from "react";
import { apiGet, apiSend, apiPost, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type Category = { id: number; name: string; slug: string };

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export default function AdminCategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [newName, setNewName] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [moveTo, setMoveTo] = useState("");
  const [message, setMessage] = useState<{
    tone: "error" | "ok";
    text: string;
  } | null>(null);

  useEffect(() => {
    apiGet<Category[]>("/categories")
      .then(setCategories)
      .catch((err: unknown) =>
        setMessage({
          tone: "error",
          text: errorText(err, "Could not load categories."),
        }),
      );
  }, []);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setMessage(null);
    try {
      const created = await apiPost<Category>("/categories", { name: newName });
      setCategories((list) =>
        [...list, created].sort((a, b) => a.name.localeCompare(b.name)),
      );
      setNewName("");
    } catch (err: unknown) {
      setMessage({
        tone: "error",
        text: errorText(err, "Could not add the category."),
      });
    }
  }

  async function saveEdit(category: Category) {
    setMessage(null);
    try {
      const updated = await apiSend<Category>(
        "PATCH",
        `/categories/${category.id}`,
        { name: editName },
      );
      setCategories((list) =>
        list.map((item) => (item.id === updated.id ? updated : item)),
      );
      setEditingId(null);
    } catch (err: unknown) {
      setMessage({
        tone: "error",
        text: errorText(err, "Could not rename the category."),
      });
    }
  }

  async function remove(category: Category, target?: string) {
    setMessage(null);
    const query = target ? `?move_to=${encodeURIComponent(target)}` : "";
    try {
      await apiSend<undefined>("DELETE", `/categories/${category.id}${query}`);
      setCategories((list) => list.filter((item) => item.id !== category.id));
      setDeletingId(null);
    } catch (err: unknown) {
      setDeletingId(category.id);
      setMessage({
        tone: "error",
        text: errorText(err, "Could not delete the category."),
      });
    }
  }

  return (
    <main style={{ ...page, maxWidth: 640 }}>
      <h1>Categories</h1>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <form
        onSubmit={add}
        style={{ display: "flex", gap: 8, marginBottom: 16 }}
      >
        <input
          aria-label="New category name"
          value={newName}
          onChange={(event) => setNewName(event.target.value)}
          style={{ ...field, marginBottom: 0 }}
        />
        <button type="submit" style={{ ...button, width: "auto" }}>
          Add category
        </button>
      </form>
      <ul style={{ listStyle: "none", padding: 0 }}>
        {categories.map((category) => (
          <li
            key={category.id}
            style={{
              borderBottom: "1px solid var(--border)",
              padding: "10px 0",
            }}
          >
            {editingId === category.id ? (
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  aria-label={`Name for ${category.name}`}
                  value={editName}
                  onChange={(event) => setEditName(event.target.value)}
                  style={{ ...field, marginBottom: 0 }}
                />
                <button type="button" onClick={() => saveEdit(category)}>
                  Save
                </button>
              </div>
            ) : (
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span style={{ flex: 1 }}>{category.name}</span>
                <button
                  type="button"
                  onClick={() => {
                    setEditingId(category.id);
                    setEditName(category.name);
                  }}
                >
                  Edit
                </button>
                <button type="button" onClick={() => remove(category)}>
                  Delete
                </button>
              </div>
            )}
            {deletingId === category.id && (
              <div
                style={{
                  display: "flex",
                  gap: 8,
                  marginTop: 8,
                  alignItems: "center",
                }}
              >
                <label>
                  Move courses to{" "}
                  <select
                    value={moveTo}
                    onChange={(event) => setMoveTo(event.target.value)}
                  >
                    <option value="">Choose a category</option>
                    {categories
                      .filter((item) => item.id !== category.id)
                      .map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                  </select>
                </label>
                <button
                  type="button"
                  disabled={!moveTo}
                  onClick={() => remove(category, moveTo)}
                >
                  Delete and move courses
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </main>
  );
}
