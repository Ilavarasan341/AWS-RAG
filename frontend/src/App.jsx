import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import AuthenticatedRoutes from "./authContainers/AthenticatedRoutes";
import UnAuthenticatedRoutes from "./authContainers/UnAthenticatedRoutes";
import { useSelector } from "react-redux";

function App() {
  const navigate = useNavigate();
  const auth = useSelector((state) => state.auth);
  const location = useLocation();

  useEffect(() => {
    if (location.pathname === '/') {
      if (auth?.token) {
        navigate("/chat-bot", { replace: true });
      } else {
        navigate("/chat-bot", { replace: true });
      }
    }

  }, [auth?.token, navigate , location.pathname]);
  

  const getRoutes = () => {
    if (auth?.token) {
      return <AuthenticatedRoutes />;
    }
    return <UnAuthenticatedRoutes />;
  };

  return <>
  {getRoutes()}
  </>;
}

export default App;
