import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useValidateLoginMutation } from '../../redux/login/login.api';
import { useDispatch } from 'react-redux';
import { useNavigate } from "react-router-dom";
import { setCredentials } from '../../redux/authSlice';


const Login = () => {
  const dispatch = useDispatch()
  const navigate = useNavigate()
  const [formData, setFormData] = useState({
    email: '',
    password: ''
  });
  const [isLoading, setIsLoading] = useState(false);
  const [showParticles, setShowParticles] = useState(false);

  // APi
  const [login] = useValidateLoginMutation()

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    setShowParticles(true);

    try {
      const payload = {
        username: formData?.email,
        password: formData?.password
      }
      const data = await login(payload).unwrap();
      localStorage.setItem('token', data?.user?.access_token);
      localStorage.setItem('id', data.user?.id);
      const token = data?.user?.access_token;
      if (token) {
        dispatch(setCredentials(data?.user))
        navigate('/chat-bot')
      }

    } catch (error) {
      if (error.data?.detail) {
        alert(error.data.detail);
      } else {
        alert('Login failed: ' + error.message);
      }
    } finally {
      setIsLoading(false);
      setTimeout(() => setShowParticles(false), 2000);
    }
  };

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value
    });
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-blue-900 to-purple-900 flex items-center justify-center p-4 relative overflow-hidden">
      {/* Animated Background Elements */}
      <div className="absolute inset-0">
        {/* Neural Network Lines */}
        <div className="absolute inset-0 opacity-20">
          {[...Array(20)].map((_, i) => (
            <motion.div
              key={i}
              className="absolute h-px bg-gradient-to-r from-transparent via-cyan-400 to-transparent"
              style={{
                top: `${Math.random() * 100}%`,
                left: 0,
                width: '100%',
              }}
              animate={{
                opacity: [0, 1, 0],
                x: [-100, 100],
              }}
              transition={{
                duration: 3 + Math.random() * 2,
                repeat: Infinity,
                delay: Math.random() * 2,
              }}
            />
          ))}
        </div>

        {/* Floating AI Icons */}
        <div className="absolute inset-0">
          {['🤖', '🧠', '⚡', '🔍', '💡', '🌐'].map((icon, i) => (
            <motion.div
              key={i}
              className="absolute text-2xl opacity-30"
              style={{
                left: `${Math.random() * 100}%`,
                top: `${Math.random() * 100}%`,
              }}
              animate={{
                y: [0, -20, 0],
                rotate: [0, 180, 360],
              }}
              transition={{
                duration: 5 + i,
                repeat: Infinity,
                delay: i * 0.5,
              }}
            >
              {icon}
            </motion.div>
          ))}
        </div>

        {/* Particle Effect on Login */}
        <AnimatePresence>
          {showParticles && (
            <>
              {[...Array(50)].map((_, i) => (
                <motion.div
                  key={i}
                  className="absolute w-2 h-2 bg-cyan-400 rounded-full"
                  initial={{
                    opacity: 1,
                    scale: 0,
                    x: window.innerWidth / 2,
                    y: window.innerHeight / 2,
                  }}
                  animate={{
                    opacity: 0,
                    scale: 1,
                    x: window.innerWidth / 2 + (Math.random() - 0.5) * 500,
                    y: window.innerHeight / 2 + (Math.random() - 0.5) * 500,
                  }}
                  transition={{
                    duration: 2,
                    ease: "easeOut",
                  }}
                  exit={{ opacity: 0 }}
                />
              ))}
            </>
          )}
        </AnimatePresence>
      </div>

      {/* Login Card */}
      <motion.div
        initial={{ opacity: 0, y: 50, scale: 0.9 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.8, type: "spring" }}
        className="relative z-10 bg-gray-800/30 backdrop-blur-lg rounded-2xl border border-cyan-500/20 p-8 w-full max-w-md shadow-2xl"
      >
        {/* Header */}
        <div className="text-center mb-8">
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ delay: 0.2, type: "spring" }}
            className="w-16 h-16 bg-gradient-to-r from-cyan-400 to-blue-500 rounded-full mx-auto mb-4 flex items-center justify-center"
          >
            <span className="text-2xl">🤖</span>
          </motion.div>
          <h1 className="text-3xl font-bold bg-gradient-to-r from-cyan-400 to-blue-500 bg-clip-text text-transparent">
            NeuroSync AI
          </h1>
          <p className="text-gray-400 mt-2">Intelligent Conversation Platform</p>
        </div>

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Email Field */}
          <div>
            <label className="block text-sm font-medium text-cyan-300 mb-2">
              <i className="fas fa-envelope mr-2"></i>
              Email Address
            </label>
            <motion.div whileFocus={{ scale: 1.02 }} className="relative">
              <input
                type="email"
                name="email"
                value={formData.email}
                onChange={handleChange}
                autoComplete='off'
                required
                className="w-full px-4 py-3 bg-gray-900/50 border border-cyan-500/30 rounded-lg focus:outline-none focus:border-cyan-400 focus:ring-2 focus:ring-cyan-400/20 text-white transition-all duration-300"
                placeholder="Enter your email"
              />
              <motion.div
                className="absolute right-3 top-3 text-cyan-400"
                animate={{ rotate: formData.email ? 360 : 0 }}
                transition={{ duration: 0.5 }}
              >
                <i className="fas fa-at"></i>
              </motion.div>
            </motion.div>
          </div>

          {/* Password Field */}
          <div>
            <label className="block text-sm font-medium text-cyan-300 mb-2">
              <i className="fas fa-lock mr-2"></i>
              Password
            </label>
            <motion.div whileFocus={{ scale: 1.02 }} className="relative">
              <input
                type="password"
                name="password"
                value={formData.password}
                onChange={handleChange}
                required
                className="w-full px-4 py-3 bg-gray-900/50 border border-cyan-500/30 rounded-lg focus:outline-none focus:border-cyan-400 focus:ring-2 focus:ring-cyan-400/20 text-white transition-all duration-300"
                placeholder="Enter your password"
              />
              <motion.div
                className="absolute right-3 top-3 text-cyan-400"
                animate={{ scale: formData.password ? 1.1 : 1 }}
              >
                <i className="fas fa-key"></i>
              </motion.div>
            </motion.div>
          </div>

          {/* Submit Button */}
          <motion.button
            type="submit"
            disabled={isLoading}
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            className="w-full py-3 px-4 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-600 hover:to-blue-700 text-white font-semibold rounded-lg shadow-lg transition-all duration-300 relative overflow-hidden group"
          >
            <motion.div
              className="absolute inset-0 bg-gradient-to-r from-transparent via-white to-transparent opacity-30"
              animate={{
                x: isLoading ? ['0%', '100%'] : '0%',
              }}
              transition={{
                duration: 1,
                repeat: isLoading ? Infinity : 0,
              }}
            />

            <span className="relative z-10 flex items-center justify-center">
              {isLoading ? (
                <>
                  <motion.div
                    animate={{ rotate: 360 }}
                    transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                    className="w-5 h-5 border-2 border-white border-t-transparent rounded-full mr-2"
                  />
                  Authenticating...
                </>
              ) : (
                <>
                  <i className="fas fa-brain mr-2"></i>
                  Access Neural Network
                </>
              )}
            </span>
          </motion.button>
        </form>

        {/* Additional Info */}
        <div className="mt-6 text-center">
          <p className="text-gray-400 text-sm">
            New to NeuroSync?{' '}
            <button className="text-cyan-400 hover:text-cyan-300 transition-colors duration-300">
              Request Access
            </button>
          </p>
        </div>

        {/* Status Indicator */}
        <motion.div
          className="mt-6 flex items-center justify-center space-x-2 text-sm"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 1 }}
        >
          <motion.div
            className="w-2 h-2 bg-green-400 rounded-full"
            animate={{ scale: [1, 1.5, 1] }}
            transition={{ duration: 2, repeat: Infinity }}
          />
          <span className="text-gray-400">AI Systems Online</span>
        </motion.div>
      </motion.div>

      {/* Footer */}
      <div className="absolute bottom-4 left-0 right-0 text-center">
        <p className="text-gray-500 text-sm">
          Powered by Advanced Neural Networks • v2.1.4
        </p>
      </div>
    </div>
  );
};

export default Login;