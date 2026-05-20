#!/bin/bash
# Chạy tuần tự từng batch 10 trang, tránh bị Cloudflare block khi song song
# Tổng: 139 trang, mỗi batch ~50 jobs => ~700 jobs

set -e  # dừng nếu có lỗi

PYTHON="${PYTHON:-python3}"

batches=(
    "1 10"
    "11 20"
    "21 30"
    "31 40"
    "41 50"
    "51 60"
    "61 70"
    "71 80"
    "81 90"
    "91 100"
    "101 110"
    "111 120"
    "121 130"
    "131 139"
)

total=${#batches[@]}
current=0

for batch in "${batches[@]}"; do
    current=$((current + 1))
    start=$(echo $batch | cut -d' ' -f1)
    end=$(echo $batch | cut -d' ' -f2)
    echo "[$current/$total] Crawling pages $start to $end..."
    $PYTHON crawler.py $start $end
    echo "[$current/$total] Done: recruit_${start}_${end}.json"
    # Nghỉ 5 giây giữa các batch để tránh rate-limit
    if [ $current -lt $total ]; then
        sleep 5
    fi
done

echo ""
echo "=== All done! ==="
echo "Files created:"
ls -lh recruit_*.json
