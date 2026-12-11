package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

// HealthResponse is returned by the /healthz endpoint.
type HealthResponse struct {
	Status string `json:"status"`
	Uptime string `json:"uptime"`
}

// Server wraps an http.Server and remembers when it started.
type Server struct {
	http    *http.Server
	started time.Time
}

// NewServer registers the routes and returns a server ready to run.
func NewServer(addr string) *Server {
	s := &Server{started: time.Now()}
	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", s.handleHealth)
	s.http = &http.Server{Addr: addr, Handler: mux, ReadHeaderTimeout: 5 * time.Second}
	return s
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(HealthResponse{Status: "ok", Uptime: time.Since(s.started).String()})
}

// Run serves until SIGINT/SIGTERM, then shuts down gracefully within 10 seconds.
func (s *Server) Run() error {
	errs := make(chan error, 1)
	go func() { errs <- s.http.ListenAndServe() }()

	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	select {
	case err := <-errs:
		return err
	case <-stop:
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	return s.http.Shutdown(ctx)
}

func main() {
	if err := NewServer(":8080").Run(); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
