import { useState } from "react"
import { User, Mail, LockKeyhole, Eye, EyeOff, UserPlus } from "lucide-react"
import { Link, useNavigate } from "react-router-dom"
import { useAuth } from "../../context/AuthContext"

const RegisterPage = () => {
    const {register} = useAuth()
    const navigate = useNavigate()

    const [formData, setFormData] = useState({
        username: "",
        email: "",
        first_name: "",
        last_name: "",
        password: "",
        password_confirm: ""
    });

    const [showPassword, setShowPassword] = useState(false)
    const [showConfirmPassword, setShowConfirmPassword] = useState(false)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState("")

    const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
        const {name, value} = event.target;

        setFormData(previous => ({
            ...previous,
            [name]: value
        }));
    }

    const handleRegister = async (
        event: React.FormEvent<HTMLFormElement>
    ) => {
        event.preventDefault()

        setError("");

        if (formData.password !== formData.password_confirm) {
            setError("passwords do not match.")
            return
        }

        setLoading(true)

        try{
            await register(formData);

            navigate("/dashboard", {replace: true})
        } catch (err) {
            console.error("Registration failed:", err);

            const responseData = (
                err as {
                    response?: {
                        data?: Record<string, unknown>
                    }
                }
            )?.response?.data;

            if (responseData) {
                const messages = Object.entries(responseData)
                .map(([field, value]) => {
                    const message = Array.isArray(value) ? value.join(" ") : String(value);
                    return `${field}: ${message}`
                });

                setError(messages.join(" | "));
            } else {
                setError("Registration failed. Please try again.")
            }
        } finally {
            setLoading(false)
        }
    }
  return (
    <main className="flex min-h-screen items-center justifi-center
    bg-slate-950 px-4 py8">
        <div className="w-full max-w-md rounded-2xl border
        border-slate-800 bg-slate-900 p-8 shadow-2xl">
            <div className="mb-8 text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center
                justify-center rounded-2xl bg-blue-600">
                    <UserPlus className="h-7 w-7 text-white" />
                </div>
                <h1 className="text-2xl font-bold text-white">
                    Create an account
                </h1>
                <p className="mt-2 text-sm text-slate-400">
                    Join and start conversations with people.
                </p>
            </div>

            <form
            onSubmit={handleRegister}
            className="space-y-4"
            >
                {/* username */}
                <div>
                    <label
                    className="mb-2 block text-sm font-medium text-slate-300"
                    >
                        Username
                    </label>
                    <div className="relative">
                        <User className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-500"/>
                        <input
                        type="text"
                        name="username"
                        value={formData.username}
                        onChange={handleChange}
                        placeholder="Choose a username"
                        autoComplete="username"
                        required
                        className="w-full rounded-lg border border-slate-700 bg-slate-800 py-3 pl-11
                        pr-4 text-white outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"

                        />
                    </div>
                </div>
                { /* Email */}
                <div>
                    <label className="mb-2 block text-sm font-medium text-slate-300">
                        Email address
                    </label>
                    <div className="relative">
                        <Mail className="absolute left-3 top-1/2 h-5 w-5 -translate-1/2 text-slate-500" />
                        <input
                        type="email"
                        name="email"
                        value={formData.email}
                        onChange={handleChange}
                        placeholder="Enter your email"
                        autoComplete="email"
                        required
                        className="w-full rounded-lg border border-slate-700 bg-slate-800
                        py-3 pl-11 pr-4 text-white outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
                        />
                    </div>
                </div>
                {/* First and last name */}
                <div className="grid grid-cols-2 gap-3">
                    <div>
                        <label className="mb-2 block text-sm font-medium text-slate-300">
                            First name
                        </label>
                        <input
                        type="text"
                        name="first_name"
                        value={formData.first_name}
                        onChange={handleChange}
                        placeholder="First name"
                        className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-3 text-white
                        outline-none transtition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
                         />
                    </div>
                    <div>
                        <label className="mb-2 block text-sm font-medium text-slate-300">
                            Last Name
                        </label>
                        <input
                        type="text"
                        name="last_name"
                        value={formData.last_name}
                        onChange={handleChange}
                        placeholder="Last name"
                        className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3
                        py-3 text-white outline-none transition focus:border-blue-500
                        focus:ring-2 focus:ring-blue-500/20"
                         />
                    </div>
                </div>

                {/* password */}
                <div>
                    <label className="mb-2 block text-sm font-medium text-slate-300">
                        Password
                    </label>
                    <div className="relative">
                        <LockKeyhole className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-500"/>
                        <input
                        type={showPassword ? "text" : "password"}
                        name="password"
                        value={formData.password}
                        onChange={handleChange}
                        placeholder="Create a password"
                        autoComplete="new-password"
                        required
                        className="w-full rounded-lg border border-slate-800 py-3
                        pl-11 pr-11 text-white outline-none transition focus:border-blue-500
                        focus:ring-2 focus:ring-blue-500/20"
                         />
                         <button
                         type="button"
                         onClick={() => setShowPassword(!showPassword)}
                         className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white"
                         >
                            {showPassword ? <EyeOff className="h-5 w-5" /> : 
                            <Eye className="h-5 w-5" />}
                         </button>
                    </div>
                </div>
                {/* Confirm password */}

                <div>
                    <label className="mb-2 block text-sm font-medium text-slate-300">
                        Confirm password
                    </label>
                    <div className="relative">
                        <LockKeyhole className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-500"/>
                        <input
                        type={showConfirmPassword ? "text" : "password"}
                        name="password_confirm"
                        value={formData.password_confirm}
                        onChange={handleChange}
                        placeholder="Confirm your password"
                        autoComplete="new-password"
                        required
                        className="w-full rounded-lg border border-slate-700 bg-slate-800 py-3
                        pl-11 pr-11 text-white outline-none transition
                        focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"

                         />
                         <button
                          type="button"
                         onClick={() => setShowConfirmPassword(!showPassword)}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white">
                            {showConfirmPassword ? <EyeOff className="h-5 w-5" /> :
                            <Eye className="h-5 w-5"/>}
                         </button>
                    </div>
                </div>

                {error && (
                    <p className="break-words rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
                        {error}
                    </p>
                )}

                <button 
                type="submit"
                disabled={loading}
                className="w-full rounded-lg bg-blue-600 py-3 font-semibold
                text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50">
                    {loading ? "Creating account..." : "Create account"}
                </button>
            </form>

            <p className="mt-6 text-center text-sm text-slate-400">
                Already have an account?{" "}
                <Link
                to="/login"
                className="font-semibold text-blue-400 hover:text-blue-300"
                >
                Sign in
                </Link>
            </p>
        </div>
    </main>
  )
}

export default RegisterPage