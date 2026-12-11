#include <algorithm>
#include <chrono>
#include <mutex>

namespace engine {

// Token bucket rate limiter: allows bursts up to `capacity` requests and
// refills at `rate_per_second` tokens per second. Thread-safe.
class TokenBucket {
public:
    using Clock = std::chrono::steady_clock;

    TokenBucket(double capacity, double rate_per_second)
        : capacity_(capacity), rate_(rate_per_second), tokens_(capacity), last_(Clock::now()) {}

    bool try_acquire(double tokens = 1.0) {
        std::lock_guard<std::mutex> lock(mutex_);
        refill();
        if (tokens_ < tokens) {
            return false;
        }
        tokens_ -= tokens;
        return true;
    }

private:
    void refill() {
        const auto now = Clock::now();
        const std::chrono::duration<double> elapsed = now - last_;
        tokens_ = std::min(capacity_, tokens_ + elapsed.count() * rate_);
        last_ = now;
    }

    double capacity_;
    double rate_;
    double tokens_;
    Clock::time_point last_;
    std::mutex mutex_;
};

}  // namespace engine
