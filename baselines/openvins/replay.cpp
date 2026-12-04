// Timestamp-ordered EuRoC playback for the OpenVINS MSCKF.
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include <Eigen/Geometry>
#include <opencv2/imgcodecs.hpp>

#include "core/VioManager.h"
#include "state/State.h"
#include "utils/opencv_yaml_parse.h"
#include "utils/print.h"
#include "utils/sensor_data.h"

namespace {
struct Frame {
  std::int64_t stamp;
  std::string filename;
};

std::vector<std::string> fields(std::string row) {
  if (!row.empty() && row.back() == '\r') row.pop_back();
  std::vector<std::string> result;
  std::size_t start = 0;
  for (std::size_t end; (end = row.find(',', start)) != std::string::npos; start = end + 1) {
    result.push_back(row.substr(start, end - start));
  }
  result.push_back(row.substr(start));
  return result;
}

template <class Parse>
void read_index(const std::string &path, Parse parse) {
  std::ifstream input(path);
  if (!input) throw std::runtime_error("Cannot open " + path);
  std::string row;
  std::int64_t previous = -1;
  while (std::getline(input, row)) {
    if (row.empty() || row[0] == '#' || row == "\r") continue;
    auto parts = fields(row);
    if (parts[0] == "timestamp_ns" || parts[0] == "timestamp" || parts[0] == "t_ns") continue;
    const auto timestamp = std::stoll(parts[0]);
    if (timestamp <= previous) throw std::runtime_error("Nonmonotonic sensor timestamps in " + path);
    parse(timestamp, parts);
    previous = timestamp;
  }
}

void replay(const std::string &dataset, const std::string &config, const std::string &output) {
  std::vector<Frame> frames;
  read_index(dataset + "/cam0/data.csv", [&](std::int64_t ns, const std::vector<std::string> &row) {
    if (row.size() != 2 || row[1].find_first_of("/\\") != std::string::npos)
      throw std::runtime_error("Invalid camera frame index row");
    frames.push_back({ns, row[1]});
  });
  if (frames.size() < 2) throw std::runtime_error("At least two camera frames are required");

  const auto origin = frames.front().stamp;
  std::vector<ov_core::ImuData> imu;
  read_index(dataset + "/imu0/data.csv", [&](std::int64_t ns, const std::vector<std::string> &row) {
    if (row.size() != 7) throw std::runtime_error("Invalid IMU row, expected timestamp plus six axes");
    ov_core::ImuData sample;
    sample.timestamp = (ns - origin) / 1e9 + 1.0;
    for (int i = 0; i < 3; ++i) {
      sample.wm(i) = std::stod(row[i + 1]);
      sample.am(i) = std::stod(row[i + 4]);
    }
    if (!sample.wm.allFinite() || !sample.am.allFinite()) throw std::runtime_error("Nonfinite IMU sample");
    imu.push_back(sample);
  });
  if (imu.size() < 2) throw std::runtime_error("At least two IMU samples are required");

  auto parser = std::make_shared<ov_core::YamlParser>(config);
  ov_core::Printer::setPrintLevel("INFO");
  ov_msckf::VioManagerOptions options;
  options.print_and_load(parser);
  if (!parser->successful()) throw std::runtime_error("OpenVINS could not parse its calibration and settings");
  options.use_multi_threading_subs = false;
  options.use_multi_threading_pubs = false;
  options.num_opencv_threads = 1;
  ov_msckf::VioManager estimator(options);

  std::ofstream file(output);
  if (!file) throw std::runtime_error("Could not open trajectory output");
  file << "# timestamp_s tx ty tz qx qy qz qw\n" << std::fixed;
  std::size_t source = 0, written = 0;
  std::int64_t last = -1;
  double last_image_time = -std::numeric_limits<double>::infinity();
  const double frame_period = 1.0 / options.track_frequency;
  for (const auto &frame : frames) {
    const double time = (frame.stamp - origin) / 1e9 + 1.0;
    if (time - last_image_time + 1e-6 < frame_period) continue;
    const double offset = estimator.get_state()->_calib_dt_CAMtoIMU->value()(0);
    const double time_imu = time + offset;
    if (time_imu < imu.front().timestamp || time_imu >= imu.back().timestamp) continue;
    while (source < imu.size() && (source == 0 || imu[source - 1].timestamp <= time_imu)) {
      estimator.feed_measurement_imu(imu[source++]);
    }
    const auto image = cv::imread(dataset + "/cam0/data/" + frame.filename, cv::IMREAD_GRAYSCALE);
    if (image.empty()) throw std::runtime_error("Could not decode " + frame.filename);
    ov_core::CameraData message;
    message.timestamp = time;
    message.sensor_ids = {0};
    message.images = {image};
    message.masks = {cv::Mat::zeros(image.size(), CV_8UC1)};
    estimator.feed_measurement_camera(message);
    last_image_time = time;

    const auto state = estimator.get_state();
    if (!estimator.initialized() || std::abs(state->_timestamp - time) > 1e-8) continue;
    const auto position = state->_imu->pos();
    const Eigen::Quaterniond orientation(state->_imu->Rot().transpose());
    const double state_imu = state->_timestamp + state->_calib_dt_CAMtoIMU->value()(0);
    const auto stamp = origin + std::llround((state_imu - 1.0) * 1e9);
    if (stamp <= last || !position.allFinite() || !orientation.coeffs().allFinite()) continue;
    file << stamp / 1000000000 << '.' << std::setfill('0') << std::setw(9) << stamp % 1000000000
         << std::setfill(' ') << std::setprecision(10)
         << ' ' << position.x() << ' ' << position.y() << ' ' << position.z()
         << ' ' << orientation.x() << ' ' << orientation.y() << ' ' << orientation.z()
         << ' ' << orientation.w() << '\n';
    last = stamp;
    ++written;
  }
  if (written < 2) throw std::runtime_error("OpenVINS did not initialize or produced fewer than two poses");
  file.flush();
  if (!file) throw std::runtime_error("Could not finish writing the trajectory");
  std::cout << "Exported " << written << " OpenVINS body poses for " << frames.size() << " camera frames\n";
}
} // namespace

int main(int argc, char **argv) {
  if (argc != 4) {
    std::cerr << "Usage: vislam_openvins DATASET ESTIMATOR_CONFIG OUTPUT\n";
    return 2;
  }
  try {
    replay(argv[1], argv[2], argv[3]);
  } catch (const std::exception &error) {
    std::cerr << "OpenVINS replay: " << error.what() << '\n';
    return 1;
  }
  return 0;
}
