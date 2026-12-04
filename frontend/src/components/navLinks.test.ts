import { describe, expect, it } from "vitest";
import { linksForRole } from "./navLinks";

const visitorLinks = [
  { to: "/courses", label: "Courses" },
  { to: "/login", label: "Log in" },
];

const studentLinks = [
  { to: "/", label: "Home" },
  { to: "/courses", label: "Courses" },
  { to: "/my-courses", label: "My courses" },
  { to: "/booklets", label: "My booklets" },
  { to: "/profile", label: "Profile" },
];

const staffLinks = [
  { to: "/", label: "Home" },
  { to: "/courses", label: "Courses" },
  { to: "/instructor/courses", label: "Course editor" },
  { to: "/instructor/booklets", label: "Booklets" },
  { to: "/profile", label: "Profile" },
];

describe("linksForRole", () => {
  it("gives a visitor (null role) the Courses and Log in links", () => {
    expect(linksForRole(null)).toEqual(visitorLinks);
  });

  it("gives an unknown role the same links as a visitor", () => {
    expect(linksForRole("wizard")).toEqual(visitorLinks);
  });

  it("gives a student the student links", () => {
    expect(linksForRole("student")).toEqual(studentLinks);
  });

  it("gives an assistant the staff links", () => {
    expect(linksForRole("assistant")).toEqual(staffLinks);
  });

  it("gives an instructor the staff links", () => {
    expect(linksForRole("instructor")).toEqual(staffLinks);
  });

  it("gives an admin the staff links plus the Admin link", () => {
    expect(linksForRole("admin")).toEqual([
      ...staffLinks,
      { to: "/admin", label: "Admin" },
    ]);
  });

  it("never shows a visitor the Profile link", () => {
    const paths = linksForRole(null).map((link) => link.to);
    expect(paths).not.toContain("/profile");
  });

  it("never shows a student the instructor course editor", () => {
    const paths = linksForRole("student").map((link) => link.to);
    expect(paths).not.toContain("/instructor/courses");
  });

  it.each(["assistant", "instructor", "admin"])(
    "never shows %s the Log in link",
    (role) => {
      const links = linksForRole(role);
      expect(links.map((link) => link.label)).not.toContain("Log in");
      expect(links.map((link) => link.to)).not.toContain("/login");
    },
  );

  it("gives an admin every staff link plus an Admin link to /admin", () => {
    const links = linksForRole("admin");
    for (const link of staffLinks) {
      expect(links).toContainEqual(link);
    }
    expect(links).toContainEqual({ to: "/admin", label: "Admin" });
  });

  it.each(["student", "assistant"])("never shows %s the Admin link", (role) => {
    const paths = linksForRole(role).map((link) => link.to);
    expect(paths).not.toContain("/admin");
  });
});
