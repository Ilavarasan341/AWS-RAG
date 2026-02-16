import { apiSlice } from "../apiSlice"

export const loginApi = apiSlice.injectEndpoints({
    overrideExisting: true,
    endpoints: (builder) => ({
        validateLogin: builder.mutation({
            query: (args) => ({
                method: "POST",
                url: `login`,
                body: {...args}
            })
        }),
    })
})

export const {
    useValidateLoginMutation
  
} = loginApi