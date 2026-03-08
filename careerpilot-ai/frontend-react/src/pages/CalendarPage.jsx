import { useEffect, useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

export default function CalendarPage() {
  const { state } = useSession();
  const [date, setDate] = useState(new Date().toISOString().split("T")[0]);
  const [text, setText] = useState("");
  const [todos, setTodos] = useState([]);

  async function load() {
    const data = await postJSON("/todos/list", { user_id: state.userId, date });
    setTodos(data.items || []);
  }

  useEffect(() => {
    load();
  }, [state.userId, date]);

  return (
    <section className="card stack">
      <h2>8) Calendar + Todo</h2>
      <div className="row">
        <input value={state.userId} readOnly />
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </div>
      <div className="row">
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Add task" />
        <button onClick={async () => {
          if (!text.trim()) return;
          await postJSON("/todos/create", { user_id: state.userId, date, text });
          setText("");
          await load();
        }}>Add</button>
      </div>
      <ul className="todo">
        {todos.map((t) => (
          <li key={t.id}>
            <label>
              <input type="checkbox" checked={t.done} onChange={async (e) => {
                await postJSON("/todos/update", { user_id: state.userId, todo_id: t.id, done: e.target.checked });
                await load();
              }} /> {t.text}
            </label>
            <button onClick={async () => {
              await postJSON("/todos/delete", { user_id: state.userId, todo_id: t.id });
              await load();
            }}>Delete</button>
          </li>
        ))}
      </ul>
      <button onClick={async () => {
        await postJSON("/todos/clear-date", { user_id: state.userId, date });
        await load();
      }}>Clear Day</button>
    </section>
  );
}
