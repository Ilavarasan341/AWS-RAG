import { useState, useRef, useEffect } from "react";

export default function Bot() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  const askBackend = async () => {
    if (!input.trim()) return;

    const userMessage = { role: "user", text: input };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const response = await fetch(
        `http://127.0.0.1:8000/ask?q=${encodeURIComponent(input)}`
      );

      const data = await response.json();

      const botMessage = {
        role: "bot",
        text: data.answer || data.error || "No response",
      };

      setMessages((prev) => [...prev, botMessage]);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        { role: "bot", text: "Error connecting to backend." },
      ]);
    }

    setLoading(false);
  };

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex items-center justify-center p-4">
      <div className="w-full max-w-3xl bg-gray-900/80 backdrop-blur-md border border-gray-700 rounded-3xl p-6 flex flex-col h-[85vh] shadow-2xl">
        {/* Header */}
        <div className="text-center mb-6">
          <h1 className="text-3xl font-bold text-blue-400 mb-3 tracking-wide">
            AWS RAG Chatbot
          </h1>
        </div>

        {/* Chat window */}
        <div className="flex-1 overflow-y-auto space-y-4 p-4 rounded-2xl bg-gray-800/30 border border-gray-700 shadow-inner">
          {messages.length === 0 && (
            <div className="text-center text-gray-400 py-8">
              <div className="text-lg mb-2">Welcome to AWS RAG Chatbot</div>
              <div className="text-sm">Start a conversation by typing a message below</div>
            </div>
          )}

          {messages.map((msg, index) => (
            <div
              key={index}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"
                }`}
            >
              <div
                className={`max-w-[80%] px-4 py-3 rounded-2xl text-sm ${msg.role === "user"
                    ? "bg-blue-600 text-white rounded-br-none shadow"
                    : "bg-gray-700 text-gray-100 rounded-bl-none shadow"
                  }`}
                style={{ whiteSpace: "pre-line" }}
              >
                {msg.text}
              </div>

            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="bg-gray-700 text-gray-300 px-4 py-3 rounded-2xl rounded-bl-none max-w-[50%] flex items-center gap-2 shadow">
                <div className="flex space-x-1">
                  <div className="typing-dot"></div>
                  <div className="typing-dot"></div>
                  <div className="typing-dot"></div>
                </div>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input Section */}
        <div className="mt-4 flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && askBackend()}
            placeholder="Ask something..."
            className="flex-1 p-4 rounded-2xl bg-gray-800 text-white border border-gray-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 placeholder-gray-400"
          />
          <button
            onClick={askBackend}
            disabled={loading || !input.trim()}
            className="px-8 py-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-600/30 text-white font-semibold rounded-2xl transition-colors disabled:cursor-not-allowed min-w-[100px]"
          >
            {loading ? (
              <div className="flex items-center justify-center">
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
              </div>
            ) : (
              "Send"
            )}
          </button>
        </div>
      </div>
    </div>
  );
}