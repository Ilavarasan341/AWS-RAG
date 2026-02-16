// src/redux/slices/authSlice.js
import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  token: null,
  userName: null,
  roleId: null,
  roleName:null,
  email:null
};

console.log("Initial state:", initialState);

const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    setCredentials: (state, action) => {
      console.log("Setting credentials with action payload:", action);
      state.token = action.payload.access_token;
      state.userName = action.payload.name;
      state.roleId = action.payload.id;
      state.roleName = action.payload.role;
      state.email= action.payload.email;
    },
    logout: (state) => {
      state.token = null;
      state.userName = null;
      state.roleId = null;
      state.roleName = null;
    },
  },
});

export const { setCredentials, logout } = authSlice.actions;
export default authSlice.reducer;
