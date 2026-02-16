// src/redux/api/apiSlice.js
import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";

const baseQuery = fetchBaseQuery({
  baseUrl: "http://localhost:8000/auth/",
  prepareHeaders: (headers, { getState }) => {
    const token = getState().auth.token; 
    if (token) {
      headers.set("authorization", `Bearer ${token}`);
    }
    return headers;
  },
});

// Optional: wrapper for handling refresh token or logging
const baseQueryWithReauth = async (args, api, extraOptions) => {
  let result = await baseQuery(args, api, extraOptions);

  if (result.error && result.error.status === 401) {
    console.warn("Unauthorized! Token expired or invalid.");
    // Optionally trigger logout or token refresh here
    // e.g. dispatch(logout())
  }

  return result;
};

export const apiSlice = createApi({
  reducerPath: "api",
  baseQuery: baseQueryWithReauth,
  tagTypes: [], 
  endpoints: () => ({}), 
});
