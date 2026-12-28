cmake_minimum_required(VERSION 3.16)
project(knotoid_dbc_batch LANGUAGES CXX)

set(KNOTOID_SOURCE "" CACHE PATH "Path to a clean Knoto-ID 1.4.0 source checkout")
if(NOT KNOTOID_SOURCE OR NOT EXISTS "${KNOTOID_SOURCE}/src/DoubleBranchedCover.hh")
  message(FATAL_ERROR "Set KNOTOID_SOURCE to the pinned Knoto-ID source tree")
endif()

find_package(Boost REQUIRED COMPONENTS regex)
add_subdirectory("${KNOTOID_SOURCE}" "${CMAKE_BINARY_DIR}/knotoid-upstream" EXCLUDE_FROM_ALL)

add_executable(knotoid_dbc_batch main.cpp)
target_compile_features(knotoid_dbc_batch PRIVATE cxx_std_14)
target_include_directories(knotoid_dbc_batch PRIVATE "${KNOTOID_SOURCE}/src")
target_link_libraries(knotoid_dbc_batch PRIVATE
  polygon_objects
  planardiagram_objects
  planargraph_objects
  polynomialinvariant_objects
  polynomial_objects
  doublebranchedcover_objects
  random_objects
  Boost::regex
)
