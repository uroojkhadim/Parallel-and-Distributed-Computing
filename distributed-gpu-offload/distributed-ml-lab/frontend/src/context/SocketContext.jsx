import React, { createContext, useContext, useEffect, useState } from 'react';

const SocketContext = createContext(null);

export const SocketProvider = ({ children }) => {
  const [connected, setConnected] = useState(false);
  const [workers, setWorkers] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [activeTask, setActiveTask] = useState(null);
  const [logs, setLogs] = useState([]);

  useEffect(() => {
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsHost = window.location.origin.includes('3000') 
      ? 'localhost:8000' 
      : window.location.host;
    
    const wsUrl = `${wsProtocol}//${wsHost}/ws`;
    let socket = null;

    const connectWebSocket = () => {
      socket = new WebSocket(wsUrl);

      socket.onopen = () => {
        setConnected(true);
        setLogs(prev => [`[${new Date().toLocaleTimeString()}] Connected to Coordinator WebSocket Server`, ...prev]);
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          handleWebSocketMessage(data);
        } catch (e) {
          console.error('WebSocket parse error:', e);
        }
      };

      socket.onclose = () => {
        setConnected(false);
        setTimeout(connectWebSocket, 3000); // Reconnect loop
      };

      socket.onerror = (err) => {
        console.error('WebSocket error:', err);
      };
    };

    connectWebSocket();

    return () => {
      if (socket) socket.close();
    };
  }, []);

  const handleWebSocketMessage = (data) => {
    switch (data.type) {
      case 'INITIAL_STATE':
        setWorkers(data.workers || []);
        setTasks(data.tasks || []);
        if (data.tasks && data.tasks.length > 0) {
          setActiveTask(data.tasks[data.tasks.length - 1]);
        }
        break;

      case 'WORKER_REGISTERED':
      case 'WORKER_OFFLINE':
      case 'WORKER_STATUS_CHANGED':
        if (data.workers) setWorkers(data.workers);
        break;

      case 'WORKER_METRICS':
        setWorkers(prev => prev.map(w => {
          if (w.worker_id === data.worker_id) {
            return {
              ...w,
              cpu_percent: data.cpu_percent,
              ram_percent: data.ram_percent,
              status: data.status || w.status
            };
          }
          return w;
        }));
        break;

      case 'TASK_CREATED':
      case 'TASK_STARTED':
      case 'TASK_COMPLETED':
      case 'TASK_FAILED':
        if (data.tasks) setTasks(data.tasks);
        if (data.task) setActiveTask(data.task);
        break;

      case 'TASK_PROGRESS':
        setTasks(prev => prev.map(t => {
          if (t.task_id === data.task_id) {
            return {
              ...t,
              worker_progress: {
                ...t.worker_progress,
                [data.worker_id]: data.progress
              }
            };
          }
          return t;
        }));
        if (activeTask && activeTask.task_id === data.task_id) {
          setActiveTask(prev => ({
            ...prev,
            worker_progress: {
              ...prev?.worker_progress,
              [data.worker_id]: data.progress
            }
          }));
        }
        break;

      case 'TASK_LOG':
        setLogs(prev => [data.log, ...prev].slice(0, 100));
        break;

      default:
        break;
    }
  };

  const getOnlineWorkersCount = () => workers.filter(w => w.status !== 'OFFLINE').length;
  const getBusyWorkersCount = () => workers.filter(w => w.status === 'BUSY').length;

  const avgCpu = workers.length > 0 
    ? Math.round(workers.reduce((acc, w) => acc + (w.cpu_percent || 0), 0) / workers.length)
    : 0;

  const avgRam = workers.length > 0 
    ? Math.round(workers.reduce((acc, w) => acc + (w.ram_percent || 0), 0) / workers.length)
    : 0;

  return (
    <SocketContext.Provider value={{
      connected,
      workers,
      tasks,
      activeTask,
      setActiveTask,
      logs,
      getOnlineWorkersCount,
      getBusyWorkersCount,
      avgCpu,
      avgRam
    }}>
      {children}
    </SocketContext.Provider>
  );
};

export const useSocket = () => useContext(SocketContext);
