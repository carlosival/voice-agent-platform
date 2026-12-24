# List files in the debug directory
docker exec fastapi ls /tmp/stt_debug/

# Copy files from the debug directory
docker cp fastapi:/tmp/stt_debug/ ./stt_debug

# Remove all stopped containers, unused networks, dangling images, build cache
docker system prune -a
# Delete all failed build cache and dangling layers
docker system prune -a --volumes -f

# Enter the container
docker exec -it fastapi bash

# Start a project
docker compose build --no-cache
docker compose up -d
docker compose build --no-cache && docker compose up -d
docker compose up -d --build --force-recreate --no-deps worker-1

# Stop a project
docker compose down

# See docker containers's inside folder structure
docker compose run --rm <container_name> find . -maxdepth 3
docker run --rm -it --entrypoint sh voice-gateway:latest -c "find /app -maxdepth 3 -not -path '*/__pycache__*'"

# Inpect docker container network
docker inspect <container_name> | grep -i "NetworkSettings" -A 10

# Run profiles
docker compose --profile tools run --rm seed_db

docker compose --profile tools logs init_db

# Check for problems
docker compose --profile tools run --rm --no-deps init_db sh -c "pip install -q pyflakes && pyflakes gateway/db/models.py"

# List running containers
docker ps --format "{{json .}}" --filter "status=running"

# Start a project with debug mode
docker compose -f docker-compose.debug.yml build && docker compose -f docker-compose.debug.yml up -d

# Print environment variables
docker exec -it <container_name> printenv

# Monitor Redis
docker exec -it redis sh  
/usr/local/bin/redis-cli MONITOR | grep webrtc


# Copy from container to host
docker cp worker-1:/app/workflows/steps/stt/workers/stt_debug/f4429c22f75048beb7fdc0efed064c95_221frames.wav ./


# Copy a folder and execute inside docker
docker cp docs/examples/booking_prompt worker-1:app/booking_prompt
docker exec -it worker-1 bash /app/booking_prompt/create_booking_prompt.sh