import React, { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

// A password field with an eye button to show or hide what was typed. Accepts the same props as <input>.
export default function PasswordInput(props) {
  const [shown, setShown] = useState(false);
  return (
    <span className="pw-wrap">
      <input {...props} type={shown ? "text" : "password"} />
      <button type="button" className="pw-eye" onClick={() => setShown((s) => !s)}
        aria-label={shown ? "Hide password" : "Show password"} aria-pressed={shown} title={shown ? "Hide password" : "Show password"}>
        {shown ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </span>
  );
}