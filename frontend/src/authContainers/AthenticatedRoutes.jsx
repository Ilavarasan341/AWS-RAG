import { Routes, Route,} from "react-router-dom";
import Bot from "../components/home/Bot";

const AuthenticatedRoutes = () => {
    return (
        <div>
            <Routes>
                <Route path="/chat-bot" element={<Bot />} />
            </Routes>
        </div>
    );
};

export default AuthenticatedRoutes;
