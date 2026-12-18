import "@fontsource-variable/inter";
import "./style.css";
export const metadata = {
  title: "Rollcall · Attendance",
  description: "Classroom attendance for higher education",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
