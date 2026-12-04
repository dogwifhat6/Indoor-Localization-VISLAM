FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates cmake g++ git libboost-date-time-dev libboost-filesystem-dev \
    libboost-system-dev libboost-thread-dev libceres-dev libeigen3-dev libopencv-dev python3 \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --branch v2.7 --depth 1 https://github.com/rpng/open_vins.git /opt/openvins \
    && test "$(git -C /opt/openvins rev-parse HEAD)" = 93adc241390d13e99232652cf05cbe18a93c7bea
COPY replay.cpp /opt/openvins/ov_msckf/src/vislam_replay.cpp
RUN printf '\nadd_executable(vislam_openvins src/vislam_replay.cpp)\ntarget_link_libraries(vislam_openvins ov_msckf_lib ${thirdparty_libraries})\n' \
    >> /opt/openvins/ov_msckf/CMakeLists.txt \
    && sed -i -e 's/-g3 //g; s/-fsee //g' -e 's/-O3/-O2/g' /opt/openvins/ov_msckf/CMakeLists.txt \
    && cmake -S /opt/openvins/ov_msckf -B /opt/openvins/build -DENABLE_ROS=OFF -DENABLE_ARUCO_TAGS=OFF \
    && cmake --build /opt/openvins/build --target vislam_openvins --parallel 2
COPY replay.py /opt/openvins/replay.py
ENTRYPOINT ["python3", "/opt/openvins/replay.py"]
