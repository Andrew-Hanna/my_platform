// Which menu links each role sees. Visitors (no role) get the public links only.

export type NavLink = { to: string; label: string };

const VISITOR: NavLink[] = [
  { to: "/courses", label: "Courses" },
  { to: "/login", label: "Log in" },
];

const STUDENT: NavLink[] = [
  { to: "/", label: "Home" },
  { to: "/courses", label: "Courses" },
  { to: "/my-courses", label: "My courses" },
  { to: "/booklets", label: "My booklets" },
  { to: "/profile", label: "Profile" },
];

const STAFF: NavLink[] = [
  { to: "/", label: "Home" },
  { to: "/courses", label: "Courses" },
  { to: "/instructor/courses", label: "Course editor" },
  { to: "/instructor/booklets", label: "Booklets" },
  { to: "/profile", label: "Profile" },
];

const ADMIN: NavLink[] = [...STAFF, { to: "/admin", label: "Admin" }];

export function linksForRole(role: string | null): NavLink[] {
  if (role === "student") return STUDENT;
  if (role === "admin") return ADMIN;
  if (role === "assistant" || role === "instructor") {
    return STAFF;
  }
  return VISITOR;
}
