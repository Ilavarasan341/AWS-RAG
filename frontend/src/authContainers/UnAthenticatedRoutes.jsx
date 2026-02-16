import { Route, Routes } from "react-router-dom"
import Login from "../components/login/login"
import Bot from "../components/home/Bot";

const UnAuthenticatedRoutes = () => {
    return (
        <Routes>
            <Route path="/" element={<Login />} />
            <Route path="/chat-bot" element={<Bot />} />
        </Routes>
    )
}

export default UnAuthenticatedRoutes;